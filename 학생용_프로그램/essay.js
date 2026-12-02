'use strict';
const $ = id => document.getElementById(id);
const role = document.body.dataset.role;
let user, classes = [], problems = [], assignments = [], classId = '', currentView = 'dashboard';
let offlineSession=false;
let assignPreset=null;
let activeAnswerEditor=null;
let classroomDiagnosisView, classroomDiagnosticStudentHome;
let coursesView;
let cleanup = () => {};
// Shared by the problem editor and the AI drafting dialog. Stored values stay plain text.
// ThinkGrow is an elementary-school app: grades 1~6 only.
const GRADE_OPTIONS = [['1','초1'],['2','초2'],['3','초3'],['4','초4'],['5','초5'],['6','초6']];
const SUBJECT_OPTIONS = ['국어','수학','사회','과학','영어','도덕','실과','체육','음악','미술','바른 생활','슬기로운 생활','즐거운 생활'];
let beforeNavigate=async()=>{},reportFilter='',resumeSession=false;
// Navigation lifecycle. A view registers beforeNavigate (save or stop its work;
// throwing keeps the user on the view) and cleanup (timers, listeners). View
// entry points here use leaveCurrentView(): it awaits beforeNavigate first
// and only after that succeeds resets it and runs cleanup once. On failure
// both hooks stay as they were, so the user can retry. keepCleanup leaves the
// spent cleanup in place for a view that installs its own later on.
async function leaveCurrentView({keepCleanup=false}={}){
  await beforeNavigate();
  beforeNavigate=async()=>{};
  cleanup();
  if(!keepCleanup)cleanup=()=>{};
}
function el(tag, value, props = {}) {
  const e = document.createElement(tag);
  if (value !== undefined && value !== null) e.textContent = value;
  Object.assign(e, props);
  return e;
}
function add(parent, ...nodes) { parent.append(...nodes); return parent; }
function button(label, action, secondary = false) {
  const b = el('button', label, {type:'button', className:secondary?'secondary':'button-primary'});
  b.onclick = () => Promise.resolve().then(async()=>{if(b.dataset.busy==='true')return;b.dataset.busy='true';try{return await action();}finally{b.dataset.busy='false';}}).catch(showError);
  return b;
}
function notice(message = '', error = false) {
  if (error && message) { showError(new Error(message)); return; }
  $('notice').textContent = message;
  $('notice').className = '';
}
let appNoticeDialog = null;
let appNoticeMessage = null;
function showError(error) {
  if (error?.noticeShown) return;
  const message = error.message || String(error);
  const dialog = getAppNoticeDialog();
  if (!dialog || typeof dialog.showModal !== 'function' || !appNoticeMessage) {
    $('notice').textContent = message;
    $('notice').className = 'error';
    return;
  }
  $('app-notice-title').textContent = error.status === 401 ? '로그인이 필요합니다' : '확인이 필요합니다';
  appNoticeMessage.textContent = message;
  if (!dialog.open) dialog.showModal();
}
function getAppNoticeDialog() {
  if (appNoticeDialog?.isConnected) return appNoticeDialog;
  const dialog = document.createElement('dialog');
  if (typeof dialog.showModal !== 'function') return null;
  dialog.id = 'app-notice-dialog';
  dialog.className = 'app-notice-dialog';
  dialog.setAttribute('aria-labelledby', 'app-notice-title');
  dialog.setAttribute('aria-describedby', 'app-notice-message');
  dialog.innerHTML = '<div class="app-notice-dialog-inner"><span class="app-notice-icon" aria-hidden="true">!</span><div class="app-notice-copy"><h2 id="app-notice-title">확인이 필요합니다</h2><p id="app-notice-message"></p></div></div><form method="dialog" class="app-notice-actions"><button type="submit" class="app-notice-confirm">확인</button></form>';
  dialog.addEventListener('close', () => {
    if (resumeSession) $('login-form')?.querySelector('input')?.focus?.();
  });
  document.body.append(dialog);
  appNoticeDialog = dialog;
  appNoticeMessage = dialog.querySelector('#app-notice-message');
  return dialog;
}

const LOGIN_MOTION_MS = 380;
function loginMotionReduced() {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}
function setAuthBodyClass(name, active) {
  const classes = document.body?.classList;
  if (classes) classes.toggle(name, active);
}
function hideAuthBoot() {
  const boot = $('auth-boot');
  if (boot) boot.hidden = true;
}
function focusAuthenticatedView() {
  const workspace = $('workspace');
  const target = workspace?.querySelector?.('h1,h2') || $('primary-nav')?.querySelector?.('button,a') || $('brand-home');
  if (!target || typeof target.focus !== 'function') return;
  if (!target.hasAttribute?.('tabindex')) target.setAttribute('tabindex', '-1');
  try { target.focus({preventScroll:true}); } catch (error) { target.focus(); }
}
function showLoginView({animate = false} = {}) {
  const auth = $('auth');
  if (!auth) return;
  hideAuthBoot();
  setAuthBodyClass('auth-booting', false);
  auth.hidden = false;
  auth.classList?.remove('auth-leaving', 'auth-entering');
  setAuthBodyClass('auth-view', true);
  hidePrimaryNav();
  if ($('logout')) $('logout').hidden = !user;
  // 학생 화면: 정사각형·격자선·로고 첫 등장(student-launch.js)이 대신 맡는다.
  if (role === 'student' && typeof StudentLaunch !== 'undefined' && StudentLaunch.intro?.()) return;
  if (!auth.classList || !document.body?.classList) animate = false;
  if (!animate || loginMotionReduced()) {
    auth.classList?.remove('auth-entering');
    return;
  }
  const start = () => {
    if (auth.hidden) return;
    auth.classList?.remove('auth-entering');
    void auth.offsetWidth;
    auth.classList?.add('auth-entering');
    setTimeout(() => auth.classList?.remove('auth-entering'), 760);
  };
  if (typeof requestAnimationFrame === 'function') requestAnimationFrame(start);
  else setTimeout(start, 0);
}
// 교사 로그인 잎 전환(login-leaf.js·teacher-meadow.js)이 진행 중이면, 3D 장면이 "이제 보여 줘"라고 할 때까지 기다린다.
let loginIntro = null;
function finishLoginView({animate = false, focus = false} = {}) {
  if (loginIntro) {
    const intro = loginIntro;
    loginIntro = null;
    intro.reveal.then(async () => {
      await intro.toBackground?.();
      // 로그인 화면은 장면 뒤에서 바로 감추고, 대시보드만 기존 등장 효과로 떠오르게 한다.
      const auth = $('auth');
      if (auth) auth.hidden = true;
      intro.leaf?.close?.();
      finishLoginView({animate:false, focus});
      // 학생: 결과 창이 그대로 가운데 버튼이 되고 타일이 사방에서 모여든다.
      if (intro.student) { StudentLaunch.playIn?.(); return; }
      const workspace = $('workspace');
      if (workspace?.classList && !loginMotionReduced()) {
        workspace.classList.remove('auth-reveal');
        void workspace.offsetWidth;
        workspace.classList.add('auth-reveal');
        setTimeout(() => workspace.classList?.remove('auth-reveal'), LOGIN_MOTION_MS + 80);
      }
    });
    return;
  }
  const auth = $('auth');
  const workspace = $('workspace');
  hideAuthBoot();
  setAuthBodyClass('auth-booting', false);
  setAuthBodyClass('auth-view', false);
  if (workspace) workspace.hidden = false;
  if (user && $('logout')) $('logout').hidden = false;
  // 로그인 전환 없이 들어온 교사(새로고침·세션 유지)도 3D 들판 배경을 켠다.
  if (user && role === 'teacher' && typeof TeacherMeadow !== 'undefined' && TeacherMeadow.resume) TeacherMeadow.resume();
  if (!auth?.classList || !workspace?.classList || !document.body?.classList) animate = false;
  const finish = () => {
    if (auth) {
      auth.hidden = true;
      auth.classList?.remove('auth-leaving', 'auth-entering');
    }
    if (focus) focusAuthenticatedView();
  };
  if (!animate || !auth || auth.hidden || loginMotionReduced()) {
    finish();
    return;
  }
  auth.classList?.remove('auth-entering');
  auth.classList?.add('auth-leaving');
  if (workspace) {
    workspace.classList?.remove('auth-reveal');
    void workspace.offsetWidth;
    workspace.classList?.add('auth-reveal');
    setTimeout(() => workspace.classList?.remove('auth-reveal'), LOGIN_MOTION_MS + 80);
  }
  setTimeout(finish, LOGIN_MOTION_MS + 70);
}

let primaryNavOpen = null, navHoverCloseTimer = null;
const navHideTimers = new WeakMap();
let navContext = {group:'대시보드', label:'대시보드'};
// Teacher menu, ordered by what a teacher is doing: today → in class → assignments →
// preparing → my class → looking back → settings. Breadcrumb = [group, item label].
// The tool panel takes its group name ('수업 자료' for 함께 탐구실) from the menu, not from here.
const teacherViewMeta = {
  dashboard:['오늘','오늘'],
  calendar:['수업','시간표·달력'],
  diagnostics:['수업','생각 모으기'],
  videos:['수업','영상 질문 활동'],
  assignments:['과제·평가','과제'],
  tasks:['과제·평가','과제'],
  notices:['과제·평가','알림장'],
  courses:['수업 자료','수업 설계'],
  templates:['수업 자료','수업 템플릿'],
  problems:['수업 자료','문제은행·출제'],
  curriculum:['수업 자료','교육과정 자료'],
  classes:['우리 반','학생 명단·로그인'],
  coteachers:['우리 반','학생 명단·로그인'],
  statistics:['기록·분석','학습 분석'],
  stage4:['기록·분석','성장 기록·생기부'],
  setup:['설정','처음 설정'],
  records:['설정','계정·데이터·백업'],
  'view-settings':['설정','화면 맞춤·접근성']
};
function isCloudMode(){ return window.THINK_GROW_CLOUD === true; }
function setNavContext(group,label){ navContext = {group,label}; }
function setNavContextForView(view){
  const meta = teacherViewMeta[view] || teacherViewMeta.dashboard;
  // MENU-M7: once setup is finished the same screen is called '내 운영 설정'.
  setNavContext(meta[0], view === 'setup' && typeof teacherSetupDone === 'function' && teacherSetupDone() ? '내 운영 설정' : meta[1]);
}
// MENU-M7: has the teacher finished the first setup? Unknown counts as not finished, so the
// menu keeps showing '처음 설정'. Online, the school checks must also be done.
function teacherSetupDone(){
  const setup = typeof teacherSetup === 'undefined' ? null : teacherSetup;
  if(!setup || setup.completed !== true) return false;
  return !(setup.cloud && setup.cloud.data_access_allowed === false);
}
// Base items. Cloud modules wrap teacherNavGroups() and push their own items into
// 'learn' (or 'live'/'settings'); arrangeTeacherNav() then files every item, theirs
// included, by TEACHER_NAV_LAYOUT so one table decides where things live. Source order
// follows that table: 수업(시간표→생각 모으기→영상→게임), 수업 자료(교육과정→문제→탐구→설계).
function teacherNavGroups(){
  const groups = [
    { id:'today', label:'오늘', view:'dashboard' },
    { id:'live', label:'수업', items:[
      {view:'calendar', label:'시간표·달력', description:'주·월·학년도 보기, 과제 마감과 학사 일정'},
      ...(typeof classroomDiagnosisView === 'function' ? [
        {view:'diagnostics', label:'생각 모으기', description:'수업 중 학생 생각 바로 확인'}
      ] : []),
      {view:'videos', label:'영상 질문 활동', description:'영상 장면마다 질문 넣고 답 받기'},
      ...(!isCloudMode() || window.THINK_GROW_CLOUD_GAME_LINKS === true ? [
        {href:isCloudMode()?'/cloud-games.html':'game-hub.html', id:'cloud-game-link', label:'게임 관제실', description:'수업 게임 방 열기, 전체 게임, 공유·관리'},
        {href:'vote.html', id:'cloud-vote-link', label:'익명 투표·룰렛', description:'익명 투표와 룰렛 추첨'}
      ] : [])
    ]},
    { id:'learn', label:'과제·평가', items:[
      {view:'assignments', label:'과제', description:'평가·일반 과제와 퀘스트 내고 확인·채점'},
      ...(typeof announcementsView === 'function' ? [
        {view:'notices', label:'알림장', description:'학급 알림장 올리고 읽음 확인'}
      ] : [])
    ]},
    { id:'prepare', label:'수업 자료', items:[
      {view:'curriculum', label:'교육과정 자료', description:'성취기준과 교육과정 자료 찾기'},
      {view:'problems', label:'문제은행·출제', description:'문항과 평가 기준 만들고 공유'},
      {utility:'inquiry', label:'함께 탐구실', description:'모둠 탐구 활동방, 직소 협동학습 포함'},
      // Course design exists only online; the local classroom server has no screen for it.
      ...(typeof coursesView==='function'
        ? [{view:'courses', label:'수업 설계', description:'단원·차시 짜기, 템플릿으로 시작, 학급 공개'}]
        : [{view:'templates', label:'수업 템플릿', description:'수업 흐름 틀 고르고 다시 쓰기'}]),
      // Peer of the game control room: find, upload and manage games and materials.
      ...(!isCloudMode() || window.THINK_GROW_CLOUD_GAME_LINKS === true ? [
        {href:isCloudMode()?'/marketplace.html':'local-marketplace.html', id:'marketplace-link', label:'마켓플레이스', description:'인기 자료와 게임·문항·수업 자료 찾고 올리기'}
      ] : [])
    ]},
    { id:'class', label:'우리 반', items:[
      {view:'classes', label:'학생 명단·로그인', description:'학생 명부와 접속 코드·로그인 링크'}
    ]},
    { id:'records', label:'기록·분석', items:[
      {view:'statistics', label:'학습 분석', description:'학생·학급 학습 결과와 성취 근거'},
      {view:'stage4', label:'성장 기록·생기부', description:'성장 기록 모아 생기부 문안 쓰기'}
    ]},
    { id:'settings', label:'설정', items:[
      ...(typeof teacherSetupDone === 'function' && teacherSetupDone() ? [] : [{view:'setup', label:'처음 설정', description:'학교·개인정보·AI 설정을 한 번 마치기'}]),
      {view:'records', label:'계정·데이터·백업', description:'계정 인증, 알림, AI 연결, 백업'},
      {utility:'settings', label:'화면 맞춤·접근성', description:'글자 크기·고대비·줄 간격 바꾸기'}
    ]}
  ];
  if(!isCloudMode()){
    groups.find(group=>group.id==='live')?.items.push({href:'./', label:'기존 학급 화면', description:'이전 학급·게임 화면'});
  }
  return groups;
}
// Where each item lives, keyed by view, utility ('u:'), id ('#') or href, in menu
// order. Items not listed stay in the group they were added to.
const TEACHER_NAV_LAYOUT = {
  live:['calendar','diagnostics','u:class-focus','videos','#cloud-game-link','#cloud-vote-link','./'],
  learn:['assignments','notices','u:adaptive-diagnostics','u:ai-tutoring'],
  prepare:['curriculum','problems','u:inquiry','courses','templates','#marketplace-link','u:external-links'],
  class:['classes','u:seating','u:guardian-sharing','u:attendance','u:wellbeing','u:points','u:class-showcase'],
  records:['statistics','stage4'],
  settings:['setup','records','u:settings']
};
// Step numbers for the '수업 자료' group, in preparation order.
const TEACHER_NAV_STEPS = { curriculum:1, problems:2, 'u:inquiry':3 };
// What must exist before an item opens. Keys follow TEACHER_NAV_LAYOUT. The menu and the
// '오늘' screen read this one table; the server still decides what is allowed.
const TEACHER_NAV_NEEDS = {
  problems:['curriculumOrLater'],
  'u:inquiry':['problems'],
  courses:['problems'],
  assignments:['problems'],
  'u:adaptive-diagnostics':['curriculum','problems'],
  statistics:['graded']
};
// An item whose own screen already has material never locks, whatever else is missing.
// Value: the fact that says so (facts.assignments is a count, the rest are booleans).
const TEACHER_NAV_OPEN_IF = {
  assignments:'assignments',
  'u:inquiry':'inquiry',
  courses:'courses',
  'u:adaptive-diagnostics':'adaptive'
};
// Why an unmet need keeps an item shut, and which menu item to open first.
const TEACHER_NAV_WHY = {
  curriculumOrLater:{reason:"교육과정 자료를 넣거나 건너뛰면 열려요", open:'curriculum'},
  problems:{reason:'문항을 1개 이상 만들면 열려요', open:'problems'},
  curriculum:{reason:'교육과정 자료를 넣으면 열려요', open:'curriculum'},
  graded:{reason:'채점을 1건 이상 확정하면 열려요', open:'assignments'}
};
const TEACHER_NAV_STATE_TEXT = { done:'완료', todo:'할 차례', later:'나중에', locked:'잠김' };
const TEACHER_NAV_RENAME = {
  'u:attendance':'출결 참고'
};
function teacherNavKeys(item){
  return [item.view, item.utility && 'u:'+item.utility, item.id && '#'+item.id, item.href].filter(Boolean);
}
function arrangeTeacherNav(groups){
  if(!Array.isArray(groups)) return groups;
  const homeOf = {}, rank = {};
  Object.entries(TEACHER_NAV_LAYOUT).forEach(([id, keys]) => keys.forEach((key, index) => { homeOf[key] = id; rank[key] = index; }));
  const byId = new Map(groups.map(group => [group.id, group]));
  const moved = [];
  groups.forEach(group => {
    if(!Array.isArray(group.items)) return;
    group.items = group.items.filter(item => {
      const key = teacherNavKeys(item).find(k => homeOf[k]);
      if(!key || homeOf[key] === group.id || !byId.has(homeOf[key])) return true;
      moved.push([homeOf[key], item]);
      return false;
    });
  });
  moved.forEach(([id, item]) => byId.get(id).items.push(item));
  groups.forEach(group => {
    if(!Array.isArray(group.items)) return;
    const order = item => { const key = teacherNavKeys(item).find(k => k in rank); return key === undefined ? 999 : rank[key]; };
    group.items = group.items
      .map((item, index) => {
        const renamed = teacherNavKeys(item).find(k => TEACHER_NAV_RENAME[k]);
        return [order(item), index, renamed ? {...item, label:TEACHER_NAV_RENAME[renamed]} : item];
      })
      .sort((a, b) => a[0] - b[0] || a[1] - b[1])
      .map(row => row[2]);
  });
  return groups;
}
// Pure decision for one menu item. facts = {loaded, problems, curriculum, graded, later}.
// Until the facts are loaded (or when reading them failed) nothing is locked: a wrong
// guess must leave the teacher able to work, not shut out.
function teacherNavGate(keys, facts){
  const list = Array.isArray(keys) ? keys : [];
  const f = facts || {};
  const stepKey = list.find(key => Object.prototype.hasOwnProperty.call(TEACHER_NAV_STEPS, key));
  const result = {step: stepKey === undefined ? null : TEACHER_NAV_STEPS[stepKey], state:null, reason:'', needKey:null};
  if(f.loaded !== true) return result;
  const has = {
    problems: Number(f.problems) >= 1,
    curriculum: f.curriculum === true,
    graded: f.graded === true,
    later: f.later === true
  };
  const present = key => {
    const fact = TEACHER_NAV_OPEN_IF[key] && f[TEACHER_NAV_OPEN_IF[key]];
    return typeof fact === 'number' ? fact >= 1 : fact === true;
  };
  const met = need => need === 'curriculumOrLater' ? has.curriculum || has.later || has.problems : has[need];
  const needKey = list.find(key => Object.prototype.hasOwnProperty.call(TEACHER_NAV_NEEDS, key));
  // A co-teacher works on the owner's material, so nothing is locked for them.
  const openKey = list.find(key => Object.prototype.hasOwnProperty.call(TEACHER_NAV_OPEN_IF, key));
  if(needKey !== undefined && f.shared !== true && !(openKey !== undefined && present(openKey))){
    const missing = TEACHER_NAV_NEEDS[needKey].find(need => !met(need));
    if(missing){
      result.state = 'locked';
      result.reason = TEACHER_NAV_WHY[missing].reason;
      result.needKey = TEACHER_NAV_WHY[missing].open;
      return result;
    }
  }
  if(stepKey === 'curriculum') result.state = has.curriculum ? 'done' : has.later ? 'later' : 'todo';
  else if(stepKey === 'problems') result.state = has.problems ? 'done' : 'todo';
  return result;
}
// Teacher readiness (server: teacher-readiness). 'later' lives only in this browser.
let teacherReadiness = {loaded:false, curriculum:false, graded:false, inquiry:false, courses:false, adaptive:false};
let teacherReadinessAt = 0, navRepaintPending = false;
const curriculumLaterMemory = new Set();
function curriculumLaterKey(){ return 'thinkgrow-curriculum-later:' + (user && user.id); }
function readCurriculumLater(){
  if(!user || !user.id) return false;
  if(curriculumLaterMemory.has(user.id)) return true;
  try { return localStorage.getItem(curriculumLaterKey()) === '1'; } catch { return false; }
}
function saveCurriculumLater(){
  if(!user || !user.id) return;
  curriculumLaterMemory.add(user.id);
  try { localStorage.setItem(curriculumLaterKey(), '1'); } catch { /* kept for this session only */ }
}
function teacherNavFacts(){
  return {loaded:teacherReadiness.loaded, problems:Array.isArray(problems) ? problems.length : 0,
    curriculum:teacherReadiness.curriculum, graded:teacherReadiness.graded, later:readCurriculumLater(),
    assignments:Array.isArray(assignments) ? assignments.length : 0,
    shared:Array.isArray(classes) && classes.some(room => room && room.owner === false),
    inquiry:teacherReadiness.inquiry, courses:teacherReadiness.courses, adaptive:teacherReadiness.adaptive};
}
function teacherItemGate(item){ return teacherNavGate(teacherNavKeys(item), teacherNavFacts()); }
// A repaint that arrives while a menu panel is open waits for it to close: the panel is
// measured once when it opens.
function requestNavRepaint(){
  if(role !== 'teacher') return;
  if(primaryNavOpen){ navRepaintPending = true; return; }
  renderPrimaryNav();
}
function flushNavRepaint(){
  if(!navRepaintPending) return;
  setTimeout(() => {
    if(!navRepaintPending || primaryNavOpen) return;
    navRepaintPending = false;
    renderPrimaryNav();
  }, 240);
}
async function loadTeacherReadiness({repaint = true} = {}){
  if(role !== 'teacher') return;
  teacherReadinessAt = Date.now();
  const before = JSON.stringify(teacherReadiness);
  try {
    const result = await api('teacher-readiness');
    teacherReadiness = {loaded:true, curriculum:result?.curriculum === true, graded:result?.graded === true,
      inquiry:result?.inquiry === true, courses:result?.courses === true, adaptive:result?.adaptive === true};
  } catch {
    teacherReadiness = {loaded:false, curriculum:false, graded:false, inquiry:false, courses:false, adaptive:false};
  }
  if(repaint && JSON.stringify(teacherReadiness) !== before) requestNavRepaint();
}
function topicParticle(text){
  const word = String(text || '').trim();
  const code = word.charCodeAt(word.length - 1) - 0xAC00;
  return code >= 0 && code < 11172 ? (code % 28 ? '은' : '는') : '은(는)';
}
function findTeacherNavTarget(key){
  for(const group of (arrangeTeacherNav(teacherNavGroups()) || [])){
    for(const item of (group.items || [])){
      if(teacherNavKeys(item).includes(key)) return {item, group};
    }
  }
  return null;
}
// Follows "open this first" through items that are locked themselves, to the first one
// that can open. A loop (never expected) ends the search.
function firstOpenableTarget(key){
  const seen = new Set();
  while(key && !seen.has(key)){
    seen.add(key);
    const found = findTeacherNavTarget(key);
    if(!found) return null;
    const gate = teacherItemGate(found.item);
    if(gate.state !== 'locked') return found;
    key = gate.needKey;
  }
  return null;
}
async function showTeacherLockGuide(label, gate){
  const found = firstOpenableTarget(gate.needKey);
  const first = findTeacherNavTarget(gate.needKey);
  const detour = found && first && found.item.label !== first.item.label ? ` 먼저 '${found.item.label}'부터 시작해요.` : '';
  const ok = await appConfirm(`'${label}'${topicParticle(label)} 아직 잠겨 있어요. ${gate.reason}.${detour}`,
    {title:'먼저 할 일이 있어요', okLabel:found ? found.item.label + ' 열기' : '확인'});
  if(ok && found) await teacherHeroOpen(found.item, found.group);
}
// Opens an item unless it is locked; a locked one shows the guide instead.
async function openTeacherItem(item, group){
  const gate = teacherItemGate(item);
  if(gate.state === 'locked') return showTeacherLockGuide(item.label, gate);
  return teacherHeroOpen(item, group);
}
async function openTeacherView(label, view){
  const gate = teacherNavGate([view], teacherNavFacts());
  if(gate.state === 'locked') return showTeacherLockGuide(label, gate);
  return render(view);
}
function studentNavGroups(){
  const groups = [
    { id:'student-learn', label:'내 수업', items:[
      {view:'student-home', label:'과제 목록', description:'배정된 과제와 피드백'},
      ...(isCloudMode()?[{view:'student-courses', label:'수업·차시', description:'수업과 차시별 할 일'}]:[]),
      {view:'calendar', label:'주간 일정', description:'저장된 시작·마감·게시 일정'}
    ]},
    { id:'student-activities', label:'함께 활동', items:[
      {href:'inquiry.html', label:'함께 탐구실', description:'모둠 탐구 활동'},
      {href:'video-activity.html', label:'영상 질문 활동', description:'영상 시간 위치별 질문에 답하기'},
      {href:'game-entry.html', label:'학급 게임 참여', description:'게임 입장과 참여'}
    ]}
  ];
  groups[0].items.push({href:'./', label:'기존 학급·게임 화면', description:'이전 화면으로 이동'});
  const records = [];
  if(typeof studentPortfolioView === 'function') records.push({utility:'portfolio', label:'내 성장 포트폴리오', description:'내 글과 피드백 기록'});
  if(typeof studentTasksView === 'function') records.push({utility:'tasks', label:'내 할 일·알림장', description:'할 일과 알림 확인'});
  if(typeof studentPrivacyView === 'function') records.push({utility:'privacy', label:'개인정보 안내·내 요청', description:'개인정보 안내와 요청'});
  if(isCloudMode()) records.push({href:'/notifications.html', label:'알림 설정', description:'푸시와 하루 1회 이메일 요약'});
  if(typeof studentPicturePasswordView === 'function' && isCloudMode()) records.push({utility:'picture', label:'그림 비밀번호', description:'선택 로그인 설정과 해제'});
  if(typeof renderViewSettingsPanel === 'function') records.push({utility:'settings', label:'화면 맞춤·접근성 설정', description:'글자, 고대비, 줄 간격'});
  if(records.length) groups.push({id:'student-records', label:'내 기록·설정', items:records});
  return groups;
}
// ---------------------------------------------------------------------------
// Student start screen (Metro tiles) and expand/collapse screen transitions.
// Student role only. Colors come from student-metro.css (--tg-tile-*).
// ---------------------------------------------------------------------------
const METRO_ICONS = {
  task:'M5 3h10l4 4v14H5zM15 3v4h4M8 12h8M8 16h6',
  cal:'M4 6h16v14H4zM4 10h16M8 3v5M16 3v5',
  book:'M4 5c3-1 6-1 8 1 2-2 5-2 8-1v14c-3-1-6-1-8 1-2-2-5-2-8-1zM12 6v14',
  chat:'M4 5h16v11H9l-5 4z',
  search:'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5 20 20',
  video:'M3 6h13v12H3zM16 10l5-3v10l-5-3',
  game:'M6 8h12a3 3 0 0 1 3 3v3a3 3 0 0 1-5 2l-1-1H9l-1 1a3 3 0 0 1-5-2v-3a3 3 0 0 1 3-3zM8 10v4M6 12h4M15 11h.01M17 13h.01',
  sprout:'M12 21v-9M12 12C12 7 8 5 4 5c0 4 3 7 8 7zM12 10c0-4 3-6 8-6 0 4-3 6-8 6z',
  bell:'M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 20h4',
  lock:'M6 11h12v9H6zM8 11V8a4 4 0 0 1 8 0v3',
  text:'M5 6h14M12 6v13M3 19h18',
  shield:'M12 3l7 3v6c0 4-3 7-7 9-4-2-7-5-7-9V6z',
  home:'M4 11l8-7 8 7v9h-5v-6H9v6H4z',
  apps:'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
  back:'M15 5l-7 7 7 7',
  gear:'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1'
};
const METRO_TILES = {
  'student-home':['wide','task','green'], 'student-courses':['medium','book','teal'], calendar:['medium','cal','blue'],
  './':['small','home','slate'], 'inquiry.html':['wide','search','purple'], 'u:inquiry':['wide','search','purple'], inquiry:['wide','search','purple'], 'video-activity.html':['medium','video','magenta'],
  'game-entry.html':['medium','game','orange'], portfolio:['wide-short','sprout','olive'], tasks:['medium','bell','red'],
  privacy:['small','shield','slate'], '/notifications.html':['small','bell','teal'], picture:['small','lock','indigo'],
  settings:['small','text','slate'], 'ai-tutoring':['medium','chat','indigo'], 'student-settings':['medium','gear','slate']
};
const METRO_FALLBACK_COLORS = ['teal','blue','indigo','purple','magenta','orange','olive','slate'];
let metroStack = [];
function metroIcon(name, className){
  if(typeof document === 'undefined' || typeof document.createElementNS !== 'function') return null;
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  svg.setAttribute('focusable','false');
  if(className) svg.setAttribute('class', className);
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', METRO_ICONS[name] || METRO_ICONS.apps);
  path.setAttribute('fill','none');
  path.setAttribute('stroke','currentColor');
  path.setAttribute('stroke-width', name === 'back' ? '2' : '1.6');
  path.setAttribute('stroke-linecap','round');
  path.setAttribute('stroke-linejoin','round');
  svg.append(path);
  return svg;
}
function metroMotion(){
  if(role !== 'student' || typeof window === 'undefined' || typeof document === 'undefined' || !document.body) return false;
  if(typeof document.body.animate !== 'function' || typeof window.getComputedStyle !== 'function') return false;
  return !(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
}
function metroColorOf(node){
  try {
    const style = window.getComputedStyle(node);
    return style.getPropertyValue('--metro-color').trim() || style.backgroundColor;
  } catch { return ''; }
}
function metroPageColor(){ try { return window.getComputedStyle(document.body).backgroundColor; } catch { return ''; } }
function metroFull(){ return {left:'0px', top:'0px', width:window.innerWidth+'px', height:window.innerHeight+'px'}; }
function metroBox(node){ const r = node.getBoundingClientRect(); return {left:r.left+'px', top:r.top+'px', width:r.width+'px', height:r.height+'px'}; }
function metroLayer(color, frame){
  const layer = document.createElement('div');
  layer.className = 'metro-fx';
  layer.setAttribute('aria-hidden','true');
  layer.style.backgroundColor = color;
  Object.assign(layer.style, frame);
  document.body.append(layer);
  return layer;
}
// Size eases out quickly; color changes mostly in the middle so the tile color
// lingers while it grows and blends into the page as it fills the screen.
function metroMorph(layer, frames, colors, duration, easing){
  return Promise.all([
    layer.animate(frames, {duration, easing, fill:'forwards'}).finished,
    layer.animate([{backgroundColor:colors[0]}, {backgroundColor:colors[1]}], {duration, easing:'cubic-bezier(.65,0,.35,1)', fill:'forwards'}).finished
  ]);
}
function metroFade(layer, duration){
  layer.animate([{opacity:1}, {opacity:0}], {duration, easing:'ease-out', fill:'forwards'}).finished
    .catch(()=>{}).then(()=>layer.remove());
}
function metroFind(key){
  if(!key || typeof document.querySelectorAll !== 'function') return null;
  return Array.from(document.querySelectorAll('[data-metro-key]')).find(node => node.dataset.metroKey === key) || null;
}
function metroFocus(entry){
  const target = entry && metroFind(entry.key);
  if(!target) return;
  const focusable = target.matches && target.matches('button,a') ? target : target.querySelector && target.querySelector('button,a');
  try { focusable?.focus({preventScroll:true}); } catch {}
}
async function metroOpen(source, go, back){
  const entry = {key:source?.dataset?.metroKey || '', color:'', back};
  metroStack.push(entry);
  if(!metroMotion() || !source || typeof source.getBoundingClientRect !== 'function'){
    try { return await go(); } catch(error) { metroStack.pop(); throw error; }
  }
  entry.color = metroColorOf(source);
  const start = metroBox(source);
  const layer = metroLayer(entry.color, start);
  try {
    await metroMorph(layer, [start, metroFull()], [entry.color, metroPageColor()], 460, 'cubic-bezier(.2,.8,.2,1)');
    await go();
    if(typeof window.scrollTo === 'function') window.scrollTo(0, 0);
  } catch(error) {
    metroStack.pop();
    throw error;
  } finally {
    metroFade(layer, 140);
  }
}
// 타일이 이미 화면 전체로 커진 뒤(student-launch.js): 색 덮개 없이 바로 들어가고, 돌아올 때는 그 색으로 타일 자리에 접힌다.
async function metroEnter(source, color, go, back){
  const entry = {key:source?.dataset?.metroKey || '', color, back};
  metroStack.push(entry);
  try {
    await go();
    if(typeof window.scrollTo === 'function') window.scrollTo(0, 0);
  } catch(error) {
    metroStack.pop();
    throw error;
  }
}
async function metroClose(go){
  const entry = metroStack.pop();
  const run = go || entry?.back || (()=>render('student-start'));
  if(!metroMotion() || !entry || !entry.color){
    try { await run(); } catch(error) { if(entry) metroStack.push(entry); throw error; }
    metroFocus(entry);
    return;
  }
  const page = metroPageColor();
  const layer = metroLayer(page, metroFull());
  try {
    await layer.animate([{opacity:0}, {opacity:1}], {duration:110, easing:'ease-in', fill:'forwards'}).finished;
    await run();
    let target = metroFind(entry.key);
    if(!target) { await new Promise(resolve => (window.requestAnimationFrame || setTimeout)(resolve)); target = metroFind(entry.key); }
    if(target){
      try { target.scrollIntoView({block:'nearest', inline:'nearest'}); } catch {}
      await metroMorph(layer, [metroFull(), metroBox(target)], [page, entry.color], 420, 'cubic-bezier(.4,0,.2,1)');
    }
  } catch(error) {
    metroStack.push(entry);
    throw error;
  } finally {
    metroFade(layer, 100);
  }
  metroFocus(entry);
}
function metroActivate(item, group){
  if(item.view) return render(item.view);
  if(item.utility) return openUtilityPanel(item.utility, group.label, item.label);
  if(item.href) return navigateTo(item.href);
}
function metroPendingAssignments(){
  return (Array.isArray(assignments) ? assignments : []).filter(a =>
    a && a.state === 'active' && !['submitted','resubmission_complete'].includes(a.submission_status));
}
function metroTile(item, group, index){
  const key = item.view || item.utility || item.href || item.label;
  const [size, icon, color] = METRO_TILES[key] || ['small', 'apps', METRO_FALLBACK_COLORS[index % METRO_FALLBACK_COLORS.length]];
  const tile = el('button', null, {type:'button', className:`metro-tile metro-${size} metro-c-${color}`});
  tile.dataset.metroKey = 'tile:' + key;
  let accessible = item.label;
  const iconNode = metroIcon(icon, 'metro-tile-icon');
  const label = el('span', item.label, {className:'metro-tile-label'});
  if(key === 'student-home'){
    const pending = metroPendingAssignments();
    const next = pending.filter(a => a.due_at && Number.isFinite(Date.parse(a.due_at)))
      .sort((a, b) => Date.parse(a.due_at) - Date.parse(b.due_at))[0];
    accessible += pending.length ? `, 해야 할 과제 ${pending.length}개` : ', 지금 할 과제 없음';
    if(next) accessible += `, 다음 마감 ${next.title || '이름 없는 과제'}`;
    const faces = el('span', null, {className:'metro-faces' + (next ? ' is-live' : '')});
    const first = el('span', null, {className:'metro-face'});
    if(iconNode) first.append(iconNode);
    first.append(el('span', String(pending.length), {className:'metro-count'}),
      el('span', pending.length ? `해야 할 과제가 ${pending.length}개 있어요` : '지금 할 과제가 없어요', {className:'metro-face-big'}), label);
    faces.append(first);
    if(next){
      const second = el('span', null, {className:'metro-face'});
      second.append(el('span', '마감 ' + stamp(next.due_at), {className:'metro-face-meta'}),
        el('span', next.title || '이름 없는 과제', {className:'metro-face-big'}),
        el('span', item.label, {className:'metro-tile-label'}));
      faces.append(second);
    }
    tile.append(faces);
  } else {
    if(iconNode) tile.append(iconNode);
    tile.append(label);
  }
  if(item.description) accessible += ', ' + item.description;
  tile.setAttribute('aria-label', accessible);
  tile.title = item.label;
  tile.onclick = () => {
    if(tile.dataset.busy === 'true') return;
    tile.dataset.busy = 'true';
    const go = () => metroActivate(item, group), back = () => render('student-start');
    // 시작 타일 판(student-launch.js)이면 누른 타일이 먼저 화면 전체로 커지고, 그 색을 돌아올 때 쓴다.
    const grow = typeof StudentLaunch !== 'undefined' && StudentLaunch.enlarge ? StudentLaunch.enlarge(tile) : Promise.resolve(null);
    return grow.then(color => color ? metroEnter(tile, color, go, back) : metroOpen(tile, go, back))
      .catch(showError).finally(() => { tile.dataset.busy = 'false'; });
  };
  return tile;
}
function studentStart(root){
  setNavContext('시작', '시작');
  const head = el('div', null, {className:'page-context student-context metro-start-head'});
  head.dataset.metroStart = 'true';
  head.append(el('h1', '시작', {className:'metro-start-title'}));
  if(studentBoardMode()){
    head.className += ' launch-sr';
    root.append(head);
    studentBoard(root);
    return;
  }
  root.append(head);
  const panorama = el('div', null, {className:'metro-panorama'});
  studentNavGroups().forEach(group => {
    if(!group.items?.length) return;
    const section = el('section', null, {className:'metro-group'});
    const titleId = 'metro-group-' + group.id;
    section.setAttribute('aria-labelledby', titleId);
    section.append(el('h2', group.label, {className:'metro-group-title', id:titleId}));
    const tiles = el('div', null, {className:'metro-tiles'});
    group.items.forEach((item, index) => tiles.append(metroTile(item, group, index)));
    section.append(tiles);
    panorama.append(section);
  });
  root.append(panorama);
}
// 시작 타일 판: 원본 8칸 바람개비 + 남는 메뉴를 모은 '설정' 칸. 배치·전환은 student-launch.css/js.
// 고대비 화면은 예전 파노라마 그대로 둔다.
const LAUNCH_ORDER = ['student-home','calendar','student-courses','video-activity.html','game-entry.html','tasks','inquiry.html','portfolio'];
function studentBoardMode(){
  return role === 'student' && !document.body?.classList?.contains?.('theme-high-contrast');
}
function launchMenus(){
  const all = [];
  studentNavGroups().forEach(group => (group.items || []).forEach(item => all.push({item, group})));
  const keyOf = entry => entry.item.view || entry.item.utility || entry.item.href || entry.item.label;
  const main = [];
  LAUNCH_ORDER.forEach(key => { const entry = all.find(x => keyOf(x) === key); if(entry) main.push(entry); });
  const rest = all.filter(entry => !main.includes(entry));
  while(main.length < 8 && rest.length) main.push(rest.shift());
  return {main, rest};
}
function studentBoard(root){
  const {main, rest} = launchMenus();
  const board = el('div', null, {className:'launch-board' + (rest.length ? ' has-hub' : '')});
  board.setAttribute('role', 'group');
  board.setAttribute('aria-label', '시작 메뉴');
  const place = (tile, index) => { tile.className += ' launch-tile launch-t' + (index + 1); board.append(tile); };
  main.forEach((entry, index) => place(metroTile(entry.item, entry.group, index), index));
  if(rest.length){
    const hub = {view:'student-settings', label:'설정', description:rest.map(entry => entry.item.label).join(', ')};
    place(metroTile(hub, {id:'student-records', label:'내 기록·설정'}, 8), 8);
  }
  const center = el('button', null, {type:'button', className:'launch-center'});
  center.setAttribute('aria-label', '내 메뉴');
  center.setAttribute('aria-expanded', 'false');
  board.append(center);
  root.append(board);
  if(typeof StudentLaunch !== 'undefined' && StudentLaunch.board) StudentLaunch.board(board);
}
// '설정' 칸: 시작 판에 자리가 없는 메뉴(개인정보·알림·그림 비밀번호·화면 맞춤·기존 화면)를 모아 보여 준다.
function studentSettings(root){
  setNavContext('내 기록·설정', '설정');
  const context = el('div', null, {className:'page-context student-context'});
  context.append(el('span', '내 기록·설정'), el('span', '/', {className:'context-separator'}), el('strong', '설정'));
  root.append(context);
  const list = el('div', null, {className:'launch-settings'});
  launchMenus().rest.forEach(({item, group}) => {
    const row = el('button', null, {type:'button', className:'launch-setting'});
    row.append(el('strong', item.label), el('span', item.description || ''));
    row.onclick = () => Promise.resolve(metroActivate(item, group)).catch(showError);
    list.append(row);
  });
  root.append(list);
}
function studentMetroDecorate(){
  if(role !== 'student') return;
  const root = $('workspace');
  const context = root && typeof root.querySelector === 'function' ? root.querySelector('.page-context') : null;
  if(!context || context.dataset.metroStart === 'true' || context.querySelector('.metro-back')) return;
  const back = el('button', null, {type:'button', className:'metro-back'});
  back.setAttribute('aria-label', '이전 화면으로');
  back.title = '이전 화면으로';
  const icon = metroIcon('back');
  if(icon) back.append(icon);
  back.onclick = () => {
    if(back.dataset.busy === 'true') return;
    back.dataset.busy = 'true';
    return metroClose().catch(showError).finally(() => { back.dataset.busy = 'false'; });
  };
  context.prepend(back);
}
function primaryNavItem(item, group, index){
  const active = item.label === navContext.label;
  const gate = role === 'teacher' ? teacherItemGate(item) : null;
  const locked = !!gate && gate.state === 'locked';
  const appendContent = element => {
    const label = el('span', item.label, {className:'nav-item-label'});
    if(gate && (gate.step || gate.state)){
      const head = el('span', null, {className:'nav-item-head'});
      if(gate.step) head.append(el('span', String(gate.step), {className:'nav-item-step is-' + (gate.state || 'open')}));
      head.append(label);
      if(gate.state) head.append(el('span', TEACHER_NAV_STATE_TEXT[gate.state], {className:'nav-item-state is-' + gate.state}));
      element.append(head);
    } else element.append(label);
    if(locked){
      element.classList.add('is-locked');
      element.setAttribute('aria-disabled', 'true');
    }
    const note = locked ? '잠김 · ' + gate.reason : item.description;
    if(note) {
      const description = el('span', note, {className:'nav-item-description'});
      description.id = `nav-description-${role}-${group.id}-${index}`;
      element.append(description);
      element.setAttribute('aria-describedby', description.id);
      element.setAttribute('title', note);
    }
    element.setAttribute('aria-label', item.label);
    if(active) element.setAttribute('aria-current','page');
    return element;
  };
  if(item.href){
    const link = appendContent(el('a', null, {className:'nav-item'}));
    link.href = item.href;
    if(item.id) link.id = item.id;
    link.addEventListener('click', event => {
      event.preventDefault();
      closePrimaryNav();
      navigateTo(item.href);
    });
    link.addEventListener('keydown', event => {
      if(event.key === ' '){ event.preventDefault(); link.click(); }
    });
    return link;
  }
  const action = appendContent(el('button', null, {type:'button', className:'nav-item'}));
  if(item.id) action.id = item.id;
  action.addEventListener('click', async () => {
    closePrimaryNav();
    try {
      if(role === 'teacher'){
        const now = teacherItemGate(item);
        if(now.state === 'locked'){ await showTeacherLockGuide(item.label, now); return; }
      }
      if(item.view) await render(item.view);
      else if(item.utility) await openUtilityPanel(item.utility, group.label, item.label);
    } catch(error) {
      showError(error);
    }
  });
  return action;
}
function renderPrimaryNav(){
  // Every student screen calls this right before it adds its heading, so the
  // back button is attached once that heading exists.
  if(role === 'student') Promise.resolve().then(() => { try { studentMetroDecorate(); } catch {} });
  const nav = $('primary-nav');
  if(!nav) return;
  if(!user || (role !== 'teacher' && role !== 'student')){
    hidePrimaryNav();
    return;
  }
  navRepaintPending = false;
  closePrimaryNav({immediate:true});
  nav.replaceChildren();
  const groups = role === 'student' ? studentNavGroups() : arrangeTeacherNav(teacherNavGroups());
  groups.forEach((group, index) => {
    if(group.view){
      const wrap = el('div', null, {className:'nav-group', id:`primary-nav-${role}-${group.id}`});
      const trigger = el('button', group.label, {type:'button', className:'nav-trigger'});
      if(navContext.group === group.label){ trigger.setAttribute('aria-current','page'); wrap.classList.add('is-active'); }
      trigger.addEventListener('click', async () => {
        closePrimaryNav({immediate:true});
        try { await render(group.view); } catch(error) { showError(error); }
      });
      wrap.append(trigger);
      nav.append(wrap);
      return;
    }
    if(!group.items?.length) return;
    const groupId = `primary-nav-${role}-${group.id}`;
    const menuId = `${groupId}-menu`;
    const wrap = el('div', null, {className:'nav-group', id:groupId});
    const trigger = el('button', null, {type:'button', className:'nav-trigger'});
    trigger.append(el('span', group.label), el('span', null, {className:'nav-chevron'}));
    trigger.setAttribute('aria-haspopup','true');
    trigger.setAttribute('aria-expanded','false');
    trigger.setAttribute('aria-controls', menuId);
    const menu = el('div', null, {className:'nav-dropdown', id:menuId});
    menu.setAttribute('role','group');
    menu.setAttribute('aria-label', group.label);
    menu.hidden = true;
    const inner = el('div', null, {className:'nav-dropdown-inner'});
    group.items.forEach((item, index) => inner.append(primaryNavItem(item, group, index)));
    menu.append(inner);
    setMenuInteractive(menu, false);
    wrap.append(trigger, menu);
    if(group.label === navContext.group) wrap.classList.add('is-active');
    bindPrimaryNavGroup(wrap, trigger, menu);
    nav.append(wrap);
  });
  nav.hidden = false;
  nav.setAttribute('data-role', role);
  // Teacher only: the glass lens (teacher-nav-lens.js). Students never load it.
  if(role === 'teacher') window.TeacherNavLens?.attach(nav, {
    open(wrap){ const trigger = wrap.querySelector('.nav-trigger'), menu = wrap.querySelector('.nav-dropdown'); if(trigger && menu) openPrimaryNav(wrap, trigger, menu, {byHover:true}); },
    close(){ closePrimaryNav(); }
  });
  if(role === 'teacher'){
    window.TeacherNavMorph?.attach(nav);
    bindTeacherNavLeave(nav);
  }
}
// Teacher + morph panel (data-morph, set by teacher-nav-morph.js): the track and the panel are one piece,
// so the menu stays open anywhere over the bar or the panel and folds 130ms after the pointer leaves both.
function bindTeacherNavLeave(nav){
  if(nav.__morphLeaveBound) return;
  nav.__morphLeaveBound = true;
  nav.addEventListener('pointerenter', event => { if(event.pointerType === 'mouse') clearTimeout(navHoverCloseTimer); });
  nav.addEventListener('pointerleave', event => {
    if(event.pointerType !== 'mouse' || nav.dataset.morph !== 'on' || !primaryNavOpen) return;
    clearTimeout(navHoverCloseTimer);
    navHoverCloseTimer = setTimeout(() => {
      if(primaryNavOpen && !nav.contains(document.activeElement)) closePrimaryNav();
    }, 130);
  });
}
function bindPrimaryNavGroup(wrap, trigger, menu){
  clearTimeout(navHoverCloseTimer);
  trigger.addEventListener('click', event => {
    event.preventDefault();
    const same = primaryNavOpen && primaryNavOpen.wrap === wrap;
    if(same && wrap.dataset.hoverOpened === 'true'){
      wrap.dataset.hoverOpened = 'false';
      return;
    }
    if(same) closePrimaryNav();
    else openPrimaryNav(wrap, trigger, menu);
  });
  trigger.addEventListener('keydown', event => {
    if(event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
    event.preventDefault();
    openPrimaryNav(wrap, trigger, menu, {focusFirst:event.key === 'ArrowDown', focusLast:event.key === 'ArrowUp'});
  });
  wrap.addEventListener('pointerenter', event => {
    if(event.pointerType !== 'mouse') return;
    clearTimeout(navHoverCloseTimer);
    if(primaryNavOpen && primaryNavOpen.wrap === wrap) return;
    openPrimaryNav(wrap, trigger, menu, {byHover:true});
  });
  wrap.addEventListener('pointerleave', event => {
    if(event.pointerType !== 'mouse') return;
    if(!primaryNavOpen || primaryNavOpen.wrap !== wrap || wrap.contains(document.activeElement)) return;
    if(wrap.parentElement?.dataset.morph === 'on' && wrap.parentElement.contains(event.relatedTarget)) return;
    clearTimeout(navHoverCloseTimer);
    navHoverCloseTimer = setTimeout(() => {
      if(primaryNavOpen && primaryNavOpen.wrap === wrap && !wrap.contains(document.activeElement)) closePrimaryNav();
    }, 130);
  });
  wrap.addEventListener('focusout', event => {
    if(wrap.contains(event.relatedTarget)) return;
    setTimeout(() => {
      if(primaryNavOpen && primaryNavOpen.wrap === wrap && !wrap.contains(document.activeElement)) closePrimaryNav();
    }, 0);
  });
  menu.addEventListener('keydown', event => {
    const items = Array.from(menu.querySelectorAll('a[href], button:not([disabled])'));
    if(!items.length) return;
    const current = items.indexOf(document.activeElement);
    let next = null;
    if(event.key === 'ArrowDown') next = items[(current + 1) % items.length];
    else if(event.key === 'ArrowUp') next = items[(current - 1 + items.length) % items.length];
    else if(event.key === 'Home') next = items[0];
    else if(event.key === 'End') next = items[items.length - 1];
    if(next){ event.preventDefault(); next.focus(); }
  });
}
function positionPrimaryMenu(wrap, menu){
  const mobile = window.matchMedia && window.matchMedia('(max-width: 700px)').matches;
  const rect = wrap.getBoundingClientRect();
  menu.classList.toggle('nav-dropdown-mobile', !!mobile);
  let innerStart;
  if(mobile){
    const top = Math.max(8, Math.round(rect.bottom + 6));
    innerStart = top;
    menu.style.setProperty('--nav-menu-top', top + 'px');
    menu.style.top = top + 'px';
    menu.style.left = '12px';
    menu.style.right = '12px';
    menu.style.width = 'auto';
  } else {
    innerStart = Math.round(rect.bottom) + 8;
    menu.style.removeProperty('--nav-menu-top');
    menu.style.position = 'absolute';
    menu.style.top = '100%';
    menu.style.left = '0';
    menu.style.right = 'auto';
    menu.style.width = Math.min(380, window.innerWidth - 24) + 'px';
    if(rect.left + Math.min(380, window.innerWidth - 24) > window.innerWidth - 12){
      menu.style.left = 'auto';
      menu.style.right = '0';
    }
  }
  menu.style.maxHeight = 'none';
  // On the first screen the menu bar floats at the bottom and its menus open upward.
  const dockUp = !mobile && document.body?.classList?.contains('teacher-dock') && !document.body.classList.contains('theme-high-contrast') && window.matchMedia && window.matchMedia('(min-width: 1101px)').matches;
  const available = dockUp ? Math.max(80, Math.floor(rect.top - 24)) : Math.max(80, Math.floor(window.innerHeight - innerStart - 14));
  menu.style.setProperty('--nav-menu-inner-max-height', available + 'px');
}
function openPrimaryNav(wrap, trigger, menu, {byHover = false, focusFirst = false, focusLast = false} = {}){
  const switching = !!(primaryNavOpen && primaryNavOpen.wrap !== wrap);
  if(switching) closePrimaryNav({immediate:true, switching:true});
  clearTimeout(navHoverCloseTimer);
  if(primaryNavOpen && primaryNavOpen.wrap === wrap){
    if(focusFirst || focusLast) focusNavItem(menu, focusLast ? -1 : 0);
    return;
  }
  const hideTimer = navHideTimers.get(menu);
  if(hideTimer){
    clearTimeout(hideTimer);
    navHideTimers.delete(menu);
  }
  menu.hidden = false;
  setMenuInteractive(menu, true);
  const menuInner = menu.querySelector('.nav-dropdown-inner');
  if(menuInner) menuInner.scrollTop = 0;
  menu.classList.remove('is-open');
  positionPrimaryMenu(wrap, menu);
  if(role === 'teacher') window.TeacherNavMorph?.place(wrap, menu);
  primaryNavOpen = {wrap, trigger, menu};
  wrap.dataset.hoverOpened = byHover ? 'true' : 'false';
  wrap.classList.add('is-open');
  trigger.setAttribute('aria-expanded','true');
  const schedule = (typeof window !== 'undefined' && window.requestAnimationFrame) || (callback => callback());
  schedule(() => {
    if(primaryNavOpen && primaryNavOpen.wrap === wrap) menu.classList.add('is-open');
  });
  if(role === 'teacher') window.TeacherNavMorph?.open(wrap, menu, {switching});
  if(focusFirst || focusLast) focusNavItem(menu, focusLast ? -1 : 0);
}
function focusNavItem(menu, index){
  const items = Array.from(menu.querySelectorAll('a[href], button:not([disabled])'));
  const item = index < 0 ? items[items.length - 1] : items[index];
  item?.focus?.();
}
function setMenuInteractive(menu, interactive){
  if(interactive){
    menu.removeAttribute('inert');
    menu.removeAttribute('aria-hidden');
  } else {
    menu.setAttribute('inert','');
    menu.setAttribute('aria-hidden','true');
  }
  menu.inert = !interactive;
  menu.querySelectorAll('a[href], button').forEach(item => {
    if(interactive) item.removeAttribute('tabindex');
    else item.setAttribute('tabindex','-1');
  });
}
function closePrimaryNav({focus = false, immediate = false, switching = false} = {}){
  clearTimeout(navHoverCloseTimer);
  if(!primaryNavOpen) return;
  const previous = primaryNavOpen;
  primaryNavOpen = null;
  previous.wrap.classList.remove('is-open');
  previous.wrap.dataset.hoverOpened = 'false';
  previous.trigger.setAttribute('aria-expanded','false');
  previous.menu.classList.remove('is-open');
  setMenuInteractive(previous.menu, false);
  if(role === 'teacher' && !switching) window.TeacherNavMorph?.close(previous.menu, {immediate});
  const focusWasInside = document.activeElement && previous.menu.contains(document.activeElement);
  if(focus || focusWasInside) previous.trigger.focus();
  const existingTimer = navHideTimers.get(previous.menu);
  if(existingTimer){
    clearTimeout(existingTimer);
    navHideTimers.delete(previous.menu);
  }
  if(immediate){
    previous.menu.hidden = true;
  } else {
    const timer = setTimeout(() => {
      if(!previous.menu.classList.contains('is-open')) previous.menu.hidden = true;
      navHideTimers.delete(previous.menu);
    }, 190);
    navHideTimers.set(previous.menu, timer);
  }
  if(typeof flushNavRepaint === 'function') flushNavRepaint();
}
function hidePrimaryNav(){
  closePrimaryNav({immediate:true});
  const nav = $('primary-nav');
  if(nav) nav.hidden = true;
}
async function navigateTo(href){
  try {
    await leaveCurrentView();
  } catch(error) {
    showError(error);
    return;
  }
  window.location.assign(href);
}
// 옛 주소(inquiry.html 등)가 보내 주는 ?view=<화면>[&activity_id=<id>]. 아는 화면만 열고, 모르는 값은 무시한다.
const TEACHER_URL_VIEWS = {
  inquiry: {utility:'inquiry', group:'수업 자료', label:'함께 탐구실', ready:() => typeof window !== 'undefined' && Boolean(window.ThinkGrowInquiryTeacher)},
  // 온라인에서 cloud-vote-ui.js가 실려 있을 때만 열린다. 교실 서버(LAN)에서는 무시한다.
  vote: {utility:'vote', group:'수업', label:'익명 투표·룰렛', ready:() => typeof window !== 'undefined' && Boolean(window.ThinkGrowVoteUi)},
  // 문제은행은 유틸리티가 아니라 화면이다. 게임 문항 세트 화면이 '문제은행에서 만들기'로 보내 준다.
  problems: {screen:'problems', label:'문제은행·출제', ready:() => true}
};
// 게임 문항 세트 화면에서 왔을 때만 값이 있다. 문제은행 맨 위에 돌아가기 띠를 둔다. 페이지를 새로 열면 없어진다.
let gameContentReturn = null;
function parseTeacherViewParam(search){
  let params;
  try { params = new URLSearchParams(search || ''); } catch { return null; }
  const view = params.get('view') || '';
  if(!Object.prototype.hasOwnProperty.call(TEACHER_URL_VIEWS, view)) return null;
  const id = params.get('activity_id') || '';
  const from = view === 'problems' && params.get('from') === 'game-content' ? 'game-content' : '';
  const room = params.get('class_id') || '';
  params.delete('view'); params.delete('activity_id');
  if(view === 'problems'){ params.delete('from'); params.delete('class_id'); }
  const rest = params.toString();
  const found = {view, activityId: /^[A-Za-z0-9_-]+$/.test(id) ? id : '', rest: rest ? '?' + rest : ''};
  if(view === 'problems'){ found.from = from; found.classId = /^[A-Za-z0-9_-]{1,128}$/.test(room) ? room : ''; }
  return found;
}
// 교사 로그인 뒤 첫 화면을 고를 때 한 번 읽고, 처리하면 주소에서 지운다.
function consumeTeacherViewParam(){
  if(role !== 'teacher' || typeof location === 'undefined') return null;
  const found = parseTeacherViewParam(location.search);
  if(!found) return null;
  try { history.replaceState(null, '', location.pathname + found.rest + (location.hash || '')); } catch {}
  return found;
}
// A reload reopens the menu screen the teacher was on: the address keeps ?view=<screen>.
// Not the first screen, not first setup, not panels (those still use the one-time links above).
function teacherStayView(view){
  if(role !== 'teacher' || !view || view === 'dashboard' || view === 'setup') return false;
  const target = findTeacherNavTarget(view);
  return Boolean(target && target.item.view === view);
}
function writeTeacherStayView(view){
  if(role !== 'teacher' || typeof location === 'undefined' || typeof history === 'undefined') return;
  let params;
  try { params = new URLSearchParams(location.search || ''); } catch { return; }
  const had = params.get('view');
  const want = teacherStayView(view) ? view : null;
  if(want === had) return;
  if(want) params.set('view', want); else params.delete('view');
  const rest = params.toString();
  try { history.replaceState(null, '', location.pathname + (rest ? '?' + rest : '') + (location.hash || '')); } catch {}
}
// Read once in start(). One-time links (they carry from / class_id / activity_id) are left to consumeTeacherViewParam.
function readTeacherStayView(){
  if(role !== 'teacher' || typeof location === 'undefined') return null;
  let params;
  try { params = new URLSearchParams(location.search || ''); } catch { return null; }
  const view = params.get('view') || '';
  if(!view || params.has('from') || params.has('class_id') || params.has('activity_id')) return null;
  if(!teacherStayView(view)) return null;
  if(teacherNavGate([view], teacherNavFacts()).state === 'locked') return null;
  return view;
}
// 클라우드 모듈이 openUtilityPanel을 (kind, group, label) 세 값으로 감싸므로, 시작할 활동은 변수로 넘긴다.
let inquiryStartActivityId = '';
async function openRequestedTeacherView(request){
  const target = request && TEACHER_URL_VIEWS[request.view];
  if(!target || !target.ready()) return;
  if(target.screen){
    if(request.from === 'game-content') gameContentReturn = {classId: request.classId || ''};
    if(request.classId && Array.isArray(classes) && classes.some(room => room && room.id === request.classId)) setClassId(request.classId);
    return openTeacherView(target.label, target.screen);
  }
  inquiryStartActivityId = request.view === 'inquiry' ? request.activityId : '';
  try { await openUtilityPanel(target.utility, target.group, target.label); }
  finally { inquiryStartActivityId = ''; }
}
async function openUtilityPanel(kind, group, label){
  try {
    await leaveCurrentView();
  } catch(error) {
    showError(error);
    return;
  }
  const inquiryKind = kind === 'inquiry' || kind === 'inquiry-jigsaw';
  const content = mountUtilityShell(group, label, {classPicker: kind !== 'settings', className: inquiryKind ? 'inquiry-view' : ''});
  if(!content) return;
  if(kind === 'settings' && typeof renderViewSettingsPanel === 'function') renderViewSettingsPanel(content);
  else if(kind === 'picture' && typeof studentPicturePasswordView === 'function') await studentPicturePasswordView(content);
  else if(kind === 'portfolio' && typeof studentPortfolioView === 'function') await studentPortfolioView(content);
  else if(kind === 'tasks' && typeof studentTasksView === 'function') await studentTasksView(content);
  else if(kind === 'privacy' && typeof studentPrivacyView === 'function') await studentPrivacyView(content);
  else if(inquiryKind && role === 'teacher' && window.ThinkGrowInquiryTeacher){
    // 함께 탐구실은 학급 선택(classId)을 따른다. 학급이 바뀌면 화면을 다시 연다.
    // 직소 협동학습 메뉴는 같은 화면을 열되 새 직소 활동 창을 먼저 띄운다. 학급이 바뀌면 일반 화면으로 다시 연다.
    const jigsawEntry = kind === 'inquiry-jigsaw';
    const inquiry = window.ThinkGrowInquiryTeacher;
    const stopWatching = watchClassChange(content, () => openUtilityPanel('inquiry', group, jigsawEntry ? '함께 탐구실' : label));
    cleanup = () => { stopWatching(); inquiry.unmount(); };
    const activityId = inquiryStartActivityId;
    inquiryStartActivityId = '';
    await inquiry.mount(content, jigsawEntry ? {activityId:'', create:'jigsaw'} : {activityId});
  }
  else content.append(el('p','이 화면은 현재 버전에서 제공되지 않습니다.', {className:'muted'}));
  renderPrimaryNav();
}
if(typeof document !== 'undefined' && typeof document.addEventListener === 'function'){
  document.addEventListener('pointerdown', event => {
    if(primaryNavOpen && !primaryNavOpen.wrap.contains(event.target)){
      // Morph panel: pressing another group's trigger switches the panel (the click opens it) instead of closing first.
      if($('primary-nav')?.dataset.morph === 'on' && event.target.closest?.('#primary-nav .nav-trigger')) return;
      closePrimaryNav();
    }
  });
  document.addEventListener('keydown', event => {
    if(event.key === 'Escape' && primaryNavOpen){
      event.preventDefault();
      closePrimaryNav({focus:true});
    }
  });
}
if(typeof window !== 'undefined' && typeof window.addEventListener === 'function'){
  window.addEventListener('resize', () => { if(primaryNavOpen) closePrimaryNav({immediate:true}); });
  window.addEventListener('scroll', () => { if(primaryNavOpen) closePrimaryNav({immediate:true}); }, {passive:true});
}
function credentialModal(title, message, onClose) {
  // One-time codes belong only in this explicitly opened dialog, never in the
  // persistent/live-region notice where they could remain after dismissal.
  notice('');
  const root = $('workspace');
  if (!root) return;
  const previousFocus = document.activeElement;
  const backdrop = el('div', null, {className:'credential-modal-backdrop'});
  const dialog = el('section', null, {className:'credential-modal', role:'dialog', ariaModal:'true', ariaLabel:title});
  const codeBox = el('pre', message, {className:'credential-code-box'});
  const copyBtn = button('내용 복사', async () => {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(message);
        copyBtn.textContent = '복사 완료';
      } catch {
        copyBtn.textContent = '복사 실패 — 내용을 선택해 복사해 주세요';
      }
    } else {
      copyBtn.textContent = '자동 복사 불가 — 내용을 선택해 복사해 주세요';
    }
  }, true);
  const printBtn = button('이 화면 인쇄', () => { if (typeof window !== 'undefined') window.print?.(); }, true);
  const closeBtn = button('확인·닫기', () => {
    backdrop.remove();
    document.body.classList?.remove('credential-modal-open');
    notice('');
    previousFocus?.focus?.();
    if (typeof onClose === 'function') Promise.resolve().then(onClose).catch(showError);
  });
  const actions = el('div', null, {className:'actions'});
  add(actions, copyBtn, printBtn, closeBtn);
  add(dialog, el('h3', title), codeBox, actions);
  dialog.onkeydown = event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      closeBtn.click();
      return;
    }
    if (event.key !== 'Tab') return;
    const focusable = Array.from(dialog.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'));
    if (!focusable.length) {
      event.preventDefault();
      dialog.focus?.();
    } else if (event.shiftKey && document.activeElement === focusable[0]) {
      event.preventDefault();
      focusable[focusable.length - 1].focus();
    } else if (!event.shiftKey && document.activeElement === focusable[focusable.length - 1]) {
      event.preventDefault();
      focusable[0].focus();
    }
  };
  backdrop.append(dialog);
  root.append(backdrop);
  document.body.classList?.add('credential-modal-open');
  closeBtn.focus?.();
}
async function api(path, data) {
  const options=data === undefined ? {cache:'no-store'} : {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  };
  let response;
  for(let attempt=0;;attempt++){
    try{response=await fetch('/api/essay/'+path,options);break;}
    catch(error){
      // Retry only read requests on a transient transport failure. Writes need
      // their existing receipt/manual retry flow to avoid duplicate actions.
      if(data!==undefined||attempt>=2)throw error;
      await new Promise(resolve=>setTimeout(resolve,attempt?450:150));
    }
  }
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error || '요청을 처리하지 못했습니다.');
    error.status = response.status;
    if (typeof result.code === 'string') error.code = result.code;
    if (response.status === 401 && user && path !== 'login' && path !== 'class-login') {
      resumeSession = true;
      showLoginView({animate:false});
      showError(error);
      error.noticeShown = true;
    }
    throw error;
  }
  return result;
}
async function apiBytes(path){
  let response;
  try{response=await fetch('/api/essay/'+path,{cache:'no-store'});}
  catch(error){throw new Error('첨부를 내려받지 못했습니다. 연결을 확인해 주세요.');}
  if(!response.ok)throw Object.assign(new Error('첨부를 내려받지 못했습니다.'),{status:response.status});
  return new Uint8Array(await response.arrayBuffer());
}
function offlineReady(){return typeof EssayOffline!=='undefined'&&EssayOffline.ready();}
async function syncOfflineDrafts(){
  if(!offlineReady()||EssayOffline.isOffline()||!navigator.onLine)return {sent:0,conflicts:[]};
  const records=await EssayOffline.pendingDrafts(),conflicts=[];let sent=0;
  for(const record of records){
    if(offlineSession)break;
    const payload=record.pending||{
      assignment_id:record.assignment,body:record.body,structured_answer:record.structured_answer||null,
      expected_version:Number(record.baseVersion)||0,submit:false,media_ids:[],
      request_id:'offline-'+record.revision
    };
    if(payload.submit)continue;
    try{
      await api('answer',{...payload,submit:false});
      await EssayOffline.remove(record.assignment,record.client,record.revision);
      sent+=1;
    }catch(error){
      if(error.status===409)conflicts.push(record.assignment);
      else if(!error.status)break;
    }
  }
  if(sent)notice('오프라인에서 쓴 초안 '+sent+'개를 서버에 저장했습니다. 제출은 과제에서 직접 확인해 주세요.');
  if(conflicts.length)notice('서버 답안과 충돌한 초안 '+conflicts.length+'개는 자동으로 덮어쓰지 않았습니다. 해당 과제를 열어 서버 최신 답안과 비교해 주세요.',true);
  return {sent,conflicts};
}
async function refreshOfflineCourses(){
  if(!offlineReady()||EssayOffline.isOffline()||!navigator.onLine)return;
  if(navigator.connection?.saveData||['slow-2g','2g'].includes(navigator.connection?.effectiveType))return;
  const summaries=await EssayOffline.courseSummaries();
  for(const summary of summaries){
    try{
      const offering=await api('course-offering-detail?id='+encodeURIComponent(summary.id));
      const assignments={},files=[];
      for(const unit of offering.units||[])for(const session of unit.sessions||[])for(const item of session.items||[]){
        if(item.kind!=='assignment'||!item.assignment_id)continue;
        let detail;try{detail=await api('detail?assignment_id='+encodeURIComponent(item.assignment_id));}catch{continue;}
        assignments[item.assignment_id]=detail;
        for(const file of detail.problem?.attachments||[]){
          if(!file?.id)continue;
          try{files.push({attachment_id:file.id,assignment_id:item.assignment_id,name:file.name,mime:file.mime,sha256:file.sha256,bytes:await apiBytes('attachment?id='+encodeURIComponent(file.id)+'&assignment_id='+encodeURIComponent(item.assignment_id))});}
          catch{files.push({attachment_id:file.id,assignment_id:item.assignment_id,name:file.name,mime:file.mime,sha256:file.sha256,reason:'첨부를 내려받지 못했습니다.'});}
        }
      }
      await EssayOffline.prepareCourse(offering,assignments,files);
    }catch(error){
      if(error.status===404){await EssayOffline.setRemoteStatus(summary.id,'archived');continue;}
      if(!error.status)continue;
    }
  }
}
function offlineConnectionNotice(){
  if(typeof navigator==='undefined'||navigator.onLine!==false)return;
  notice('오프라인 상태입니다. 저장한 수업 열람과 답안 초안 작성만 할 수 있습니다.',true);
}
window.addEventListener('online',()=>{
  Promise.resolve().then(reconnectOffline).then(reconnected=>{
    if(reconnected)return;
    return Promise.resolve().then(syncOfflineDrafts).then(()=>refreshOfflineCourses());
  }).catch(()=>{});
});
window.addEventListener('offline',offlineConnectionNotice);
if(typeof document!=='undefined'&&document.addEventListener){
  document.addEventListener('visibilitychange',()=>{
    if(document.visibilityState==='visible')Promise.resolve().then(reconnectOffline).catch(()=>{});
  });
}
function field(parent, label, name, value = '', type = 'text') {
  const input = el(type==='textarea'?'textarea':type==='select'?'select':'input', null, {name});
  if (input.tagName === 'INPUT') input.type = type;
  if (type !== 'select') input.value = value;
  if (type === 'checkbox') {
    const checkLabel = el('label', null, {className:'check-field'});
    checkLabel.append(input, document.createTextNode(label));
    parent.append(checkLabel);
  } else add(parent, add(el('label',label),input));
  return input;
}
function card(parent, title, index) {
  const box = el('section',null,{className:'card'});
  if(index){
    const head=el('div',null,{className:'dashboard-card-head'});
    head.append(el('p',index,{className:'eyebrow dashboard-section-index'}));
    if(title)head.append(el('h2',title));
    box.append(head);
  }else if(title) box.append(el('h2',title));
  parent.append(box); return box;
}
function foldCard(parent, title, open = false) {
  const box = el('section', null, {className: 'card fold-card'});
  const details = el('details');
  details.open = !!open;
  const summary = el('summary');
  summary.append(el('h2', title));
  details.append(summary);
  box.append(details); parent.append(box);
  return details;
}
let observationFormSeq=0;
function observationForm(parent,{classId,studentId,studentLabel,onSaved}={}){
  const seq=++observationFormSeq,form=el('div',null,{className:'observation-form'});
  form.style.maxWidth='100%';
  if(studentLabel)form.append(el('p',studentLabel+' 학생 관찰 기록',{className:'observation-form-student'}));
  const noteInput=field(form,'관찰 내용','observationNote'+seq,'','textarea');
  noteInput.id='observationNote'+seq;noteInput.maxLength=2000;noteInput.rows=4;noteInput.style.maxWidth='100%';noteInput.style.width='100%';
  noteInput.placeholder='예: 모둠 토의에서 친구의 의견을 정리해 다시 말해 주었다.';
  const counter=el('p','0 / 2000',{className:'utility-help'});
  noteInput.addEventListener('input',()=>{counter.textContent=noteInput.value.length+' / 2000';});
  form.append(counter);
  const now=new Date(),today=now.getFullYear()+'-'+String(now.getMonth()+1).padStart(2,'0')+'-'+String(now.getDate()).padStart(2,'0');
  const dateInput=field(form,'관찰 날짜','observationDate'+seq,today,'date');
  dateInput.id='observationDate'+seq;dateInput.max=today;dateInput.style.maxWidth='100%';
  const standardInput=field(form,'성취기준 (선택)','observationStandard'+seq,'');
  standardInput.id='observationStandard'+seq;standardInput.maxLength=64;standardInput.placeholder='예: [4국01-01]';standardInput.style.maxWidth='100%';
  const publicBox=field(form,'학생·보호자에게 공개','observationPublic'+seq,false,'checkbox');
  publicBox.id='observationPublic'+seq;publicBox.checked=false;
  form.append(el('p','체크하지 않으면 교사만 봅니다. 체크하면 학생 성장 포트폴리오와 보호자 화면에 보입니다.',{className:'utility-help'}));
  form.append(button('관찰 기록 저장',async()=>{
    const student=typeof studentId==='function'?studentId():studentId;
    if(!student){notice('학생을 선택해 주세요.');return;}
    const text=noteInput.value.trim();
    if(!text){notice('관찰 내용을 입력해 주세요.');return;}
    const isPublic=publicBox.checked===true;
    const result=await api('observation-create',{class_id:classId,student_id:student,note_text:text,observed_at:dateInput.value,standard_id:standardInput.value.trim()||null,is_public:isPublic});
    noteInput.value='';standardInput.value='';publicBox.checked=false;counter.textContent='0 / 2000';
    notice(isPublic?'관찰 기록을 저장했습니다. 학생·보호자에게 공개됩니다.':'관찰 기록을 저장했습니다. 교사만 볼 수 있습니다.');
    if(typeof onSaved==='function')await onSaved(result);
  }));
  parent.append(form);
  return form;
}
function option(select,value,label) { select.append(el('option',label,{value})); }
function empty(parent, message) { parent.append(el('p',message,{className:'muted'})); }
// tg-svg-start: shared SVG graphs (colours come only from essay.css classes) and the 06 student status rows.
function svgEl(tag, attrs = {}) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  Object.keys(attrs).forEach(key => node.setAttribute(key, String(attrs[key])));
  return node;
}
function svgTitled(svg, label) {
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', label);
  const title = svgEl('title');
  title.textContent = label;
  svg.append(title);
}
// parts: [{value, kind}] with kind done|miss|help|empty. One horizontal bar; a zero total draws one empty cell.
function tgBarSvg(parts, { label = '', width = 120, height = 10 } = {}) {
  const svg = svgEl('svg', { viewBox: `0 0 ${width} ${height}`, class: 'tg-svg tg-svg-bar', preserveAspectRatio: 'none' });
  svgTitled(svg, label);
  const list = (Array.isArray(parts) ? parts : []).map(part => ({ kind: part.kind, value: Math.max(0, Number(part.value) || 0) })).filter(part => part.value > 0);
  const total = list.reduce((sum, part) => sum + part.value, 0);
  if (!total) {
    svg.append(svgEl('rect', { x: 0, y: 0, width, height, rx: 3, class: 'tg-svg-empty' }));
    return svg;
  }
  let x = 0;
  list.forEach(part => {
    const w = width * part.value / total;
    svg.append(svgEl('rect', { x: x.toFixed(2), y: 0, width: w.toFixed(2), height, class: 'tg-svg-' + part.kind }));
    x += w;
  });
  return svg;
}
// points: [{x: label text, y: 0..yMax, title}]. A 640x200 line graph with 0/50/100% grid lines.
function tgLineSvg(points, { label = '', yMax = 1, yLabel = '', xLabel = '' } = {}) {
  const list = Array.isArray(points) ? points : [];
  const W = 640, H = 200, left = 40, right = 16, top = 12, bottom = 28;
  const plotW = W - left - right, plotH = H - top - bottom;
  const wrap = document.createElement('div');
  wrap.className = 'tg-svg-wrap';
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'tg-svg tg-svg-line-chart' });
  svgTitled(svg, label);
  const yAt = value => top + plotH - plotH * Math.min(1, Math.max(0, (Number(value) || 0) / (yMax || 1)));
  [[0, '0'], [0.5, '50%'], [1, '100%']].forEach(([ratio, text]) => {
    const y = top + plotH - plotH * ratio;
    svg.append(svgEl('line', { x1: left, y1: y, x2: W - right, y2: y, class: 'tg-svg-grid' }));
    const t = svgEl('text', { x: left - 6, y: y + 4, 'text-anchor': 'end', class: 'tg-svg-axis' });
    t.textContent = text;
    svg.append(t);
  });
  const xAt = index => list.length === 1 ? left + plotW / 2 : left + plotW * index / (list.length - 1);
  if (list.length > 1) {
    svg.append(svgEl('polyline', { points: list.map((p, i) => xAt(i).toFixed(1) + ',' + yAt(p.y).toFixed(1)).join(' '), class: 'tg-svg-line' }));
  }
  const showX = index => list.length <= 8 || index === 0 || index === list.length - 1 || index === Math.floor((list.length - 1) / 2);
  list.forEach((p, index) => {
    const dot = svgEl('circle', { cx: xAt(index).toFixed(1), cy: yAt(p.y).toFixed(1), r: 4, class: 'tg-svg-dot' });
    const t = svgEl('title');
    t.textContent = p.title || (p.x + ' · ' + p.y);
    dot.append(t);
    svg.append(dot);
    if (showX(index)) {
      const label = svgEl('text', { x: xAt(index).toFixed(1), y: H - 8, 'text-anchor': 'middle', class: 'tg-svg-axis' });
      label.textContent = p.x;
      svg.append(label);
    }
  });
  wrap.append(svg);
  const details = document.createElement('details');
  details.className = 'tg-svg-table';
  const summary = document.createElement('summary');
  summary.textContent = '표로 보기';
  const table = document.createElement('table');
  const head = document.createElement('tr');
  [xLabel || '순서', yLabel || '값', '내용'].forEach(text => { const th = document.createElement('th'); th.textContent = text; head.append(th); });
  table.append(head);
  list.forEach(p => {
    const row = document.createElement('tr');
    [p.x, String(Math.round((Number(p.y) || 0) / (yMax || 1) * 100)) + '%', p.title || ''].forEach(text => { const td = document.createElement('td'); td.textContent = text; row.append(td); });
    table.append(row);
  });
  details.append(summary, table);
  wrap.append(details);
  return wrap;
}
// Pure: one row per student. assignments are the class's active assignments, reports a Map (assignment id -> report),
// helpItems the class's help action items. sortMode 'number' | 'attention'.
function studentStatusRows(students, assignments, reports, helpItems, sortMode = 'number') {
  const isSubmitted = s => ['submitted', 'resubmission_complete'].includes(s?.submission_status);
  const assignmentList = Array.isArray(assignments) ? assignments : [];
  const helps = (Array.isArray(helpItems) ? helpItems : []).filter(item => item && item.category === 'help' && item.count > 0);
  const getReport = id => reports && typeof reports.get === 'function' ? reports.get(id) : reports?.[id];
  const unknown = assignmentList.filter(a => !getReport(a.id)).length;
  const rows = (Array.isArray(students) ? students : []).map(student => {
    let total = 0, submitted = 0;
    assignmentList.forEach(a => {
      const report = getReport(a.id);
      const entry = (Array.isArray(report?.students) ? report.students : []).find(s => s.student_id === student.id);
      if (!entry) return;
      total++;
      if (isSubmitted(entry)) submitted++;
    });
    const help = helps.filter(item => item.studentId ? item.studentId === student.id : (item.studentName || '') === student.name).length;
    return { id: student.id, number: student.number, name: student.name, total, submitted, missing: total - submitted, help, unknown };
  });
  const byNumber = (a, b) => (Number(a.number) || 0) - (Number(b.number) || 0) || String(a.name).localeCompare(String(b.name), 'ko');
  rows.sort(sortMode === 'attention' ? (a, b) => b.help - a.help || b.missing - a.missing || byNumber(a, b) : byNumber);
  return rows;
}
// tg-svg-end
// z6-start: 공동 교사 화면 (LAN과 온라인 공용). 권한 묶음, 상태 칩, 초대 폼, 받은 초대, 공유받은 학급.
// MENU-M6: 공동 교사 구역과 학생별 처리 기록은 학생 명단·로그인 화면(classView)에 있다. 한 번 쓰고 지우는 요청 값('coteachers'|'processing').
let classManageRequest=null;
function openClassManage(what){classManageRequest=what;return render('classes');}
// 접는 카드의 내용을 처음 펼칠 때 한 번 읽는다. 이미 펼쳐져 있으면 바로 읽는다. 실패하면 카드 안에 오류 글만 둔다.
function lazyFold(details,load){
  const run=async()=>{
    try{await load();}
    catch(error){details.append(el('p',(error&&error.message)||'불러오지 못했습니다.',{className:'error'}));}
  };
  if(details.open)return run();
  let started=false;
  details.addEventListener('toggle',()=>{
    if(details.open&&!started){started=true;run();}
  });
  return Promise.resolve();
}
// 승인된 보호자 연결이 없을 때: 안내 한 줄과 보호자 연결 화면을 여는 버튼.
function guardianLinkPointer(host,message){
  host.append(el('p',message,{className:'utility-help'}));
  const found=findTeacherNavTarget('u:guardian-sharing');
  if(found)host.append(button('보호자 연결 열기',()=>openTeacherItem(found.item,found.group),true));
}
const COTEACHER_ACTION_LABELS={read:'열람',assign:'배포·기한·재제출',grade:'채점',publish:'결과 공개',export:'CSV 다운로드',analyze:'학습 분석',game:'게임 관리 (전체 교과 권한만 가능)',vote:'익명 투표·룰렛'};
const COTEACHER_FOREIGN_SCHOOL_NOTE='다른 학교 선생님입니다. 학생 정보 공유가 학교 방침에 맞는지 확인해 주세요.';
// 묶음마다 줄 권한. 온라인만 투표(vote)가 있다. 교과 전담은 교과를 하나 이상 골라야 한다.
function coteacherBundles(cloud){
  return [
    {key:'read',label:'열람만',actions:['read'],needSubjects:false},
    {key:'assist',label:'보조',actions:cloud?['read','assign','grade','vote']:['read','assign','grade'],needSubjects:false},
    {key:'subject',label:'교과 전담',actions:['read','assign','grade','publish','analyze'],needSubjects:true},
    {key:'custom',label:'직접 고르기',actions:null,needSubjects:false}
  ];
}
function coteacherActionKeys(cloud){return Object.keys(COTEACHER_ACTION_LABELS).filter(key=>cloud||key!=='vote');}
// 묶음과 직접 고른 권한으로 서버에 보낼 actions를 만든다. read는 항상 들어간다.
function coteacherActions(bundleKey,checked,cloud){
  const bundle=coteacherBundles(cloud).find(b=>b.key===bundleKey);
  const base=bundle&&bundle.actions?bundle.actions:Array.isArray(checked)?checked:[];
  return Array.from(new Set(['read',...base]));
}
// 지금 있는 권한에 맞는 묶음. 맞는 묶음이 없으면 직접 고르기.
function coteacherBundleFor(actions,subjects,cloud){
  const have=new Set(Array.isArray(actions)?actions:[]),hasSubjects=Array.isArray(subjects)&&subjects.length>0;
  const found=coteacherBundles(cloud).find(b=>b.actions&&b.actions.length===have.size&&b.actions.every(a=>have.has(a))&&(!b.needSubjects||hasSubjects));
  return found?found.key:'custom';
}
function coteacherPermissionText(actions,subjects,cloud){
  const key=coteacherBundleFor(actions,subjects,cloud);
  if(key!=='custom')return coteacherBundles(cloud).find(b=>b.key===key).label;
  return (Array.isArray(actions)?actions:[]).map(a=>COTEACHER_ACTION_LABELS[a]||a).join(', ')||'권한 없음';
}
function coteacherDate(value){
  if(value===null||value===undefined||value==='')return null;
  const parsed=new Date(typeof value==='number'&&value<1e12?value*1000:value);
  return Number.isNaN(parsed.getTime())?null:parsed;
}
function coteacherDateText(value){
  const d=coteacherDate(value);
  return d?'종료일: '+d.getFullYear()+'.'+String(d.getMonth()+1).padStart(2,'0')+'.'+String(d.getDate()).padStart(2,'0'):'종료일 없음';
}
function coteacherDateInput(value){
  const d=coteacherDate(value);
  return d?d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'):'';
}
// 종료일은 그날 끝까지 쓸 수 있게 그날 23시 59분으로 보낸다.
function coteacherExpiryValue(dateText){
  if(!dateText)return null;
  const parsed=new Date(dateText+'T23:59:00');
  return Number.isNaN(parsed.getTime())?null:parsed.toISOString();
}
// 상태 칩: {key, label}. 철회됨과 만료됨이 초대 상태보다 먼저다.
function coteacherState(grant,nowMs){
  const now=typeof nowMs==='number'?nowMs:Date.now(),expires=coteacherDate(grant&&(grant.expires_at!==undefined?grant.expires_at:grant.expires));
  if(grant&&grant.revoked===true)return {key:'revoked',label:'철회됨'};
  if(expires&&expires.getTime()<=now)return {key:'expired',label:'만료됨'};
  const status=grant&&grant.status?grant.status:'active';
  if(status==='pending')return {key:'pending',label:'초대 보냄'};
  if(status==='declined')return {key:'declined',label:'거절함'};
  return {key:'active',label:'수락함'};
}
function coteacherChip(state){
  const tone={pending:'badge-warning',active:'badge-success',declined:'',revoked:'',expired:''}[state.key]||'';
  return el('span',state.label,{className:('badge coteacher-chip '+tone).trim(),title:'상태'});
}
async function coteacherSendInvite(form){
  // form: {classId,login,bundle,checked,subjects,expires,revision,cloud}
  const login=String(form.login||'').trim();
  if(!login){notice(form.cloud?'교사 이메일을 입력해 주세요.':'교사 로그인 ID를 입력해 주세요.',true);return null;}
  const bundle=coteacherBundles(form.cloud).find(b=>b.key===form.bundle);
  const subjects=Array.isArray(form.subjects)?form.subjects:[];
  if(bundle&&bundle.needSubjects&&!subjects.length){notice('교과 전담은 교과를 하나 이상 골라 주세요.',true);return null;}
  const actions=coteacherActions(form.bundle,form.checked,form.cloud);
  if(subjects.length&&actions.includes('game')){notice('게임 관리 권한은 교과를 고르지 않은 전체 교과 권한에서만 줄 수 있습니다.',true);return null;}
  return api('class-grant-save',{class_id:form.classId,login,subjects,actions,expires:coteacherExpiryValue(form.expires),revision:form.revision||0});
}
async function coteacherReceivedInvites(parent){
  if(!isCloudMode())return;
  let invites;
  try{invites=await api('my-class-invites');}catch(error){return;}
  if(!Array.isArray(invites)||!invites.length)return;
  const box=card(parent,'받은 초대');
  box.className+=' coteacher-received';
  empty(box,'수락하면 그 학급이 내 학급 목록에 나타납니다. 수락하기 전에는 학생 정보를 볼 수 없습니다.');
  invites.forEach(invite=>{
    const row=el('div',null,{className:'coteacher-row'}),info=el('div',null,{className:'coteacher-info'});
    add(info,el('strong',invite.class_name||'학급',{className:'coteacher-title'}),
      el('p','보낸 선생님: '+(invite.owner_name||'선생님')+' · '+(invite.owner_school_name||'학교 정보 없음')),
      el('p','받을 권한: '+coteacherPermissionText(invite.actions,invite.subjects,true)),
      el('p','교과: '+((invite.subjects||[]).join(', ')||'전체')+' · '+coteacherDateText(invite.expires_at)));
    const buttons=el('div',null,{className:'coteacher-buttons'});
    buttons.append(button('수락',async()=>{
      await api('class-invite-respond',{class_id:invite.class_id,accept:true,revision:invite.revision});
      await refresh();await render('classes');notice('초대를 수락했습니다. 이제 이 학급이 학급 목록에 보입니다.');
    }, true),button('거절',async()=>{
      if(!await appConfirm('이 초대를 거절할까요? 거절하면 대표 선생님이 다시 초대해야 합니다.',{okLabel:'거절하기',danger:true}))return;
      await api('class-invite-respond',{class_id:invite.class_id,accept:false,revision:invite.revision});
      await render('classes');notice('초대를 거절했습니다.');
    },true));
    add(row,info,buttons);box.append(row);
  });
}
async function coteacherClassBody(host,room){
  const cloud=isCloudMode(),box=el('div',null,{className:'coteacher-class'});
  host.append(box);
  let grants;
  try{grants=await api('class-grants?class_id='+encodeURIComponent(room.id));}
  catch(error){box.append(el('p',error.message||'공동 교사 목록을 불러오지 못했습니다.',{className:'error'}));return;}
  grants=Array.isArray(grants)?grants:[];
  const list=el('div',null,{className:'coteacher-list'}),formHost=el('div',null,{className:'coteacher-form-host'});
  if(!grants.length)empty(list,'아직 공동 교사가 없습니다.');
  const showForm=(grant)=>{drawCoteacherForm(formHost,room,grants,grant);formHost.scrollIntoView?.({block:'nearest'});};
  grants.forEach(grant=>{
    const state=coteacherState(grant),row=el('div',null,{className:'coteacher-row'}),info=el('div',null,{className:'coteacher-info'});
    const head=el('div',null,{className:'coteacher-head'});
    add(head,el('strong',grant.name||'교사',{className:'coteacher-title'}),coteacherChip(state));
    add(info,head,el('p',grant.login||'',{className:'coteacher-login'}));
    if(cloud){
      info.append(el('p',grant.school_name||'학교 정보 없음',{className:'coteacher-school'}));
      if(grant.same_school===false)info.append(el('p',COTEACHER_FOREIGN_SCHOOL_NOTE,{className:'coteacher-warning'}));
    }
    info.append(el('p','권한: '+coteacherPermissionText(grant.actions,grant.subjects,cloud)+' · 교과: '+((grant.subjects||[]).join(', ')||'전체')+' · '+coteacherDateText(grant.expires_at!==undefined?grant.expires_at:grant.expires)));
    const buttons=el('div',null,{className:'coteacher-buttons'});
    const revoke=(label,message,okLabel)=>button(label,async()=>{
      if(!await appConfirm(message,{okLabel,danger:true}))return;
      await api('class-grant-save',{class_id:room.id,login:grant.login,subjects:grant.subjects||[],actions:grant.actions||['read'],revision:grant.revision,revoked:true});
      await refresh();await openClassManage('coteachers');notice(label==='초대 취소'?'초대를 취소했습니다.':'권한을 철회했습니다.');
    },true);
    if(state.key==='declined'||state.key==='revoked'){
      buttons.append(button('다시 초대',()=>showForm({...grant,_reinvite:true})));
    }else{
      buttons.append(button('권한 바꾸기',()=>showForm(grant),true));
      buttons.append(state.key==='pending'?revoke('초대 취소','이 초대를 취소할까요? 상대 선생님은 더 이상 수락할 수 없습니다.','초대 취소'):revoke('권한 철회','이 교사의 공동 학급 접근을 철회할까요?','철회하기'));
    }
    add(row,info,buttons);list.append(row);
  });
  const toolbar=el('div',null,{className:'coteacher-toolbar'});
  toolbar.append(button('공동 교사 초대',()=>showForm(null)));
  add(box,list,toolbar,formHost);
}
function drawCoteacherForm(host,room,grants,grant){
  const cloud=isCloudMode(),bundles=coteacherBundles(cloud);
  host.replaceChildren();
  const form=el('div',null,{className:'coteacher-form'});
  const editing=!!grant&&!grant._reinvite&&['pending','active','expired'].includes(coteacherState(grant).key);
  form.append(el('h3',editing?'권한 바꾸기':grant?'다시 초대':'공동 교사 초대'));
  const login=field(form,cloud?'교사 이메일':'교사 로그인 ID','coteacherLogin',grant?grant.login:'',cloud?'email':'text');
  if(grant)login.readOnly=true;
  const bundle=field(form,'권한 묶음','coteacherBundle','','select');
  bundles.forEach(b=>option(bundle,b.key,b.label));
  const summary=el('p',null,{className:'utility-help coteacher-bundle-note'});form.append(summary);
  const checkBox=el('div',null,{className:'coteacher-checks'}),checks={};
  coteacherActionKeys(cloud).forEach(key=>{
    checks[key]=field(checkBox,COTEACHER_ACTION_LABELS[key],'coteacherAction-'+key,'','checkbox');
    checks[key].checked=key==='read';
    if(key==='read')checks[key].disabled=true;
  });
  form.append(checkBox);
  const subjectBox=el('fieldset',null,{className:'coteacher-subjects'});
  subjectBox.append(el('legend','교과 (고르지 않으면 전체 교과)'));
  const subjectChecks={};
  SUBJECT_OPTIONS.forEach(name=>{subjectChecks[name]=field(subjectBox,name,'coteacherSubject','','checkbox');subjectChecks[name].value=name;});
  form.append(subjectBox);
  const expires=field(form,'종료일 (선택)','coteacherExpires','','date');
  const syncBundle=()=>{
    const chosen=bundles.find(b=>b.key===bundle.value)||bundles[0];
    checkBox.hidden=chosen.key!=='custom';
    summary.textContent=chosen.actions?'줄 권한: '+chosen.actions.map(a=>COTEACHER_ACTION_LABELS[a]).join(', ')+(chosen.needSubjects?' · 교과를 하나 이상 골라야 합니다.':''):'아래에서 줄 권한을 직접 고릅니다.';
  };
  bundle.onchange=syncBundle;
  const old=grant||null;
  if(old){
    const key=coteacherBundleFor(old.actions,old.subjects,cloud);
    bundle.value=key;
    Object.keys(checks).forEach(k=>{checks[k].checked=k==='read'||(old.actions||[]).includes(k);});
    (old.subjects||[]).forEach(name=>{if(subjectChecks[name])subjectChecks[name].checked=true;});
    expires.value=coteacherDateInput(old.expires_at!==undefined?old.expires_at:old.expires);
  }else bundle.value='assist';
  syncBundle();
  const submitLabel=editing?'변경 저장':cloud?'초대 보내기':'권한 주기';
  form.append(button(submitLabel,async()=>{
    const typed=login.value.trim().toLowerCase(),existing=grants.find(g=>String(g.login||'').toLowerCase()===typed);
    const result=await coteacherSendInvite({
      classId:room.id,login:login.value,bundle:bundle.value,checked:Object.keys(checks).filter(k=>checks[k].checked),
      subjects:SUBJECT_OPTIONS.filter(name=>subjectChecks[name].checked),expires:expires.value,revision:existing?existing.revision:0,cloud
    });
    if(!result)return;
    await refresh();await openClassManage('coteachers');
    notice(editing?'권한을 바꿨습니다.':cloud?'초대를 보냈습니다. 상대 선생님이 수락하면 권한이 생깁니다.':'권한을 주었습니다.');
  }),button('닫기',()=>host.replaceChildren(),true));
  host.append(form);
  (login.focus||function(){}).call(login);
}
function coteacherSharedClasses(parent){
  const shared=(Array.isArray(classes)?classes:[]).filter(c=>c.owner===false);
  if(!shared.length)return;
  const box=card(parent,'나와 공유된 학급');
  const cloud=isCloudMode();
  shared.forEach(room=>{
    const row=el('div',null,{className:'coteacher-row'}),info=el('div',null,{className:'coteacher-info'});
    add(info,el('strong',room.name||'학급',{className:'coteacher-title'}));
    if(room.owner_name)info.append(el('p','대표 교사: '+room.owner_name));
    info.append(el('p','내 권한: '+coteacherPermissionText(room.permissions,room.subjects,cloud)+' · 교과: '+((room.subjects||[]).join(', ')||'전체')+(room.expires_at?' · '+coteacherDateText(room.expires_at):'')));
    const buttons=el('div',null,{className:'coteacher-buttons'});
    buttons.append(button('이 학급 열기',async()=>{setClassId(room.id);await render('dashboard');}));
    add(row,info,buttons);box.append(row);
  });
}
// z6-end
function stamp(value) { return value?new Date(value).toLocaleString('ko-KR'):'—'; }
const statusNames={not_started:'미시작',draft:'작성 중',submitted:'제출 완료',resubmission_complete:'재제출 완료',revision_allowed:'수정 가능',ungraded:'미채점',grading:'채점 중',graded:'채점 완료',published:'결과 공개',active:'진행 중',scheduled:'배포 예정',closed:'마감',ended:'종료'};
const status = value => statusNames[value] || value || '미시작';
// Shared utility-screen frame. Every "extra" screen (class points, seating, ...) can call
// mountUtilityShell() to get the same path + class picker bar as the regular screens.
// Callers run leaveCurrentView() first; this function does not.
const CLASS_CHANGE_EVENT='thinkgrow:classchange';
// Single place that changes classId. Emits one event only when the value really changes;
// silent:true is for default-fitting inside refresh().
function setClassId(id, {silent=false}={}){
  const next=id||'';
  const changed=next!==classId;
  classId=next;
  const select=typeof document!=='undefined'?document.querySelector?.('.class-picker select'):null;
  if(select&&select.value!==classId)select.value=classId;
  if(changed&&!silent&&typeof document!=='undefined'&&typeof document.dispatchEvent==='function'&&typeof CustomEvent==='function'){
    document.dispatchEvent(new CustomEvent(CLASS_CHANGE_EVENT,{detail:{classId}}));
  }
}
function buildPageContext(extraClass=''){
  const context=el('div',null,{className:('page-context '+extraClass).trim()});
  context.append(el('span',navContext.group),el('span','/',{className:'context-separator'}),el('strong',navContext.label));
  return context;
}
// onClassChange runs after classId was updated (default: full render of the current view).
function buildWorkspaceToolbar({classPicker=true, onClassChange}={}){
  const top=el('div',null,{className:'workspace-toolbar'});
  top.append(buildPageContext());
  if(!classPicker)return top;
  const select=el('select',null,{'ariaLabel':'학급 선택'});
  option(select,'','학급을 선택해 주세요'); classes.forEach(c=>option(select,c.id,c.name)); select.value=classId;
  const after=onClassChange||(()=>render());
  select.onchange=async()=>{try{await beforeNavigate();setClassId(select.value);await after();}catch(error){select.value=classId;showError(error);}};
  const picker=el('label',null,{className:'class-picker'});
  picker.append(el('span','학급',{className:'class-picker-label'}),select);
  top.append(picker);
  return top;
}
function mountUtilityShell(group,label,{classPicker=true,className=''}={}){
  setNavContext(group,label);
  if(typeof writeTeacherStayView==='function')writeTeacherStayView(null);
  const root=$('workspace');
  if(!root)return null;
  root.replaceChildren();
  if(role==='student'){
    root.append(buildPageContext());
  }else{
    // render() is not used here, so turn on the teacher app shell (glass cards) the same way render() does for non-dashboard views.
    document.body?.classList?.add('teacher-app-view');
    document.body?.classList?.remove('teacher-work-view');
    // A utility screen redraws itself on thinkgrow:classchange; the whole view is not rendered again.
    root.append(buildWorkspaceToolbar({classPicker,onClassChange:()=>{}}));
  }
  const content=el('div',null,{className:('utility-view '+className).trim()});
  root.append(content);
  return content;
}
// Calls fn(classId) on thinkgrow:classchange while `content` is still on screen.
// Removes itself once the screen is gone, so a module never redraws a screen the teacher left.
function watchClassChange(content, fn){
  const handler = event => {
    if(!content || !content.isConnected){ document.removeEventListener(CLASS_CHANGE_EVENT, handler); return; }
    Promise.resolve().then(() => fn(event?.detail?.classId ?? classId)).catch(showError);
  };
  if(typeof document !== 'undefined' && typeof document.addEventListener === 'function') document.addEventListener(CLASS_CHANGE_EVENT, handler);
  return () => document.removeEventListener?.(CLASS_CHANGE_EVENT, handler);
}
// Shared helpers for utility screens (same shapes the cloud modules use locally).
function section(parent,title,description){
  const box=card(parent,title);
  if(description)box.append(el('p',description,{className:'utility-help'}));
  return box;
}
function labelled(text,control){
  const wrap=el('label',null,{className:'utility-field'});
  wrap.append(el('span',text),control);
  return wrap;
}
// short is always visible; long (string or array of strings) sits behind a "자세히" fold.
function helpNote(parent,short,long){
  const box=el('div',null,{className:'utility-help'});
  box.append(el('p',short));
  const paragraphs=(Array.isArray(long)?long:[long]).filter(t=>typeof t==='string'&&t);
  if(paragraphs.length){
    const details=el('details');
    details.append(el('summary','자세히'));
    paragraphs.forEach(t=>details.append(el('p',t)));
    box.append(details);
  }
  parent.append(box);
  return box;
}
const extraStatusNames={in_progress:'진행 중',paused:'잠시 멈춤',finished:'끝남',waiting:'기다리는 중',requested:'요청함',acknowledged:'확인함',resolved:'해결됨',ready:'준비됨',approved:'승인됨',rejected:'반려됨',pending_review:'검토 대기',reported:'신고됨',configured:'사용 가능',complete:'완료',completed:'완료',failed:'실패',pending:'대기',running:'진행 중',stale:'중단됨',queued:'대기',cancelled:'취소됨',skipped:'건너뜀',ok:'정상',error:'오류',disabled:'꺼짐',enabled:'켜짐'};
function statusText(value){
  if(!value)return '미시작';
  return Object.prototype.hasOwnProperty.call(statusNames,value)?statusNames[value]
    :Object.prototype.hasOwnProperty.call(extraStatusNames,value)?extraStatusNames[value]:'알 수 없음';
}
const assignmentStatus=value=>value==='draft'?'임시 저장':status(value);
function localDate(value) { return value?new Date(value).toISOString():null; }
// 온라인 서버는 과제 제목을 problem_title로만 보낸다(교실 서버는 title). 화면은 title을 읽으므로 맞춰 둔다.
const withProblemTitles = rows => Array.isArray(rows)
  ? rows.map(a => a && !a.title && a.problem_title ? {...a, title:a.problem_title} : a)
  : rows;
async function refresh() {
  if(role!=='teacher') { assignments = withProblemTitles(await api('assignments')); return; }
  // The three lists do not depend on each other: ask together, assign only once all three answered.
  const [assignmentRows,classRows,problemRows] = await Promise.all([api('assignments'),api('classes'),api('problems')]);
  assignments = withProblemTitles(assignmentRows);
  classes = classRows; problems = problemRows;
  if(!classes.some(c=>c.id===classId)) setClassId(classes[0]?.id || '', {silent:true});
}
async function start({animateLogin = false, loginStartedAt = null, recordLogin = false, focusAfter = false} = {}) {
  if(user.role!==role) { await api('logout',{}); throw new Error('이 화면에 맞는 계정으로 로그인해 주세요.'); }
  $('logout').hidden=false; $('identity').textContent=user.name;
  try{Object.keys(localStorage).filter(k=>k.startsWith('tg3_canvas_draft_')).forEach(k=>localStorage.removeItem(k));}catch{}
  // The menu flags and the teacher setup do not depend on refresh(), so ask for them now and only
  // wait for them below, where they were asked for before. loadTeacherReadiness() never rejects;
  // a teacher-setup failure is still thrown by the await below, the empty catch only keeps it from
  // being reported as unhandled when refresh() throws first. Online, the setup is not asked here:
  // the online build (scripts/firebase_prepare.py) replaces the next statement, character for
  // character, with a gate that asks teacher-setup first and calls refresh() only for an approved
  // account. Do not edit the next statement; the build fails when it no longer finds it.
  const readinessLoad=role==='teacher'?loadTeacherReadiness({repaint:false}):null;
  const setupLoad=role==='teacher'&&typeof onboardingView==='function'&&!isCloudMode()?api('teacher-setup'):null;
  if(setupLoad)setupLoad.catch(()=>{});
  const setupBefore=role==='teacher'&&typeof onboardingView==='function'?teacherSetup:undefined;
  $('workspace').hidden=false; await refresh();
  if(role==='student'&&typeof EssayOffline!=='undefined'){
    try{const protectedKey=await api('offline-key');await EssayOffline.unlock(user,protectedKey.key);}
    catch(error){EssayOffline.lock();notice('기기 보관을 사용하지 못했습니다. 서버 저장은 가능합니다. '+error.message,true);}
  }
  offlineSession=false;
  if(role==='student'&&offlineReady()){syncOfflineDrafts().catch(()=>{});refreshOfflineCourses().catch(()=>{});}
  if(role==='teacher'){
    // The menu needs these before its first paint; do not wait more than 2 seconds for them.
    let waitTimer;
    await Promise.race([readinessLoad, new Promise(resolve=>{waitTimer=setTimeout(resolve,2000);})]);
    clearTimeout(waitTimer);
  }
  // Online, a teacherSetup object other than the one from before the gate was just fetched by it: do not ask again.
  if(role==='teacher'&&typeof onboardingView==='function'){teacherSetup=setupLoad?await setupLoad:teacherSetup!==setupBefore?teacherSetup:await api('teacher-setup');if(!teacherSetup.completed&&!teacherSetup.revision)currentView='setup';}
  if(role==='student'&&currentView==='dashboard')currentView='student-start';
  if(role==='teacher'&&currentView!=='setup'&&new URLSearchParams(location.search).get('marketplace-share')==='problem'&&(typeof problemShareSections==='function'))currentView='problems';
  const stayView=role==='teacher'&&currentView==='dashboard'?readTeacherStayView():null;
  if(stayView)currentView=stayView;
  const requestedView=role==='teacher'&&currentView!=='setup'&&!stayView?consumeTeacherViewParam():null;
  await render();
  if(requestedView)await openRequestedTeacherView(requestedView).catch(showError);
  const readyAt=typeof performance==='object'&&typeof performance.now==='function'?performance.now():null;
  if(recordLogin&&role==='teacher'&&loginStartedAt!==null&&readyAt!==null){
    api('login-measurement',{elapsed_ms:readyAt-loginStartedAt}).catch(()=>notice('로그인은 성공했지만 시간 측정 기록은 저장하지 못했습니다.'));
  }
  finishLoginView({animate:animateLogin,focus:focusAfter});
}
async function startOffline(resumed){
  user=resumed.user; offlineSession=true; classes=[];problems=[];assignments=[];
  if(role!=='student'){await EssayOffline.forgetDevice();offlineSession=false;throw new Error('오프라인 수업은 학생 화면에서만 열 수 있습니다.');}
  $('logout').hidden=false; $('identity').textContent=(user.name||'오프라인 학생')+' · 오프라인';
  $('workspace').hidden=false;
  currentView='student-courses';
  await render();
  finishLoginView({animate:false,focus:true});
  notice('오프라인 모드입니다. 저장한 수업 열람과 답안 초안 작성만 할 수 있습니다. 서버 저장·제출은 연결 후 다시 시도해 주세요.');
}
let reconnectingOffline=null;
async function reconnectOffline(){
  const offline=offlineSession||(typeof EssayOffline!=='undefined'&&EssayOffline.isOffline());
  if(!offline)return false;
  if(typeof navigator!=='undefined'&&navigator.onLine===false)return false;
  if(reconnectingOffline)return reconnectingOffline;
  reconnectingOffline=(async()=>{
    try{
      if(role!=='student'||typeof EssayOffline==='undefined')return false;
      const session=await api('session');
      if(!session||session.role!==role)return false;
      const protectedKey=await api('offline-key');
      await refresh();
      await EssayOffline.unlock(session,protectedKey.key);
      const view=currentView,editing=!!activeAnswerEditor;
      user=session;
      offlineSession=false;
      $('identity').textContent=session.name||'';
      if(!editing)await render(view);
      const synced=await syncOfflineDrafts();
      await refreshOfflineCourses();
      if(!editing&&currentView===view)await render(view);
      if(!synced.sent&&!synced.conflicts.length)notice('다시 연결되었습니다. 이제 서버 저장과 제출을 사용할 수 있습니다.');
      return true;
    }catch(error){
      if(error.status===401){
        showLoginView({animate:false});
        if(!error.noticeShown)showError(error);
      }else{
        notice('아직 연결되지 않았습니다. 저장한 수업은 계속 열 수 있으니 잠시 후 다시 시도해 주세요.'+(error.message?' '+error.message:''),true);
      }
      return false;
    }finally{reconnectingOffline=null;}
  })();
  return reconnectingOffline;
}
function renderPictureButtons(container,catalog,onTap){
  container.replaceChildren();
  (catalog?.icons||[]).forEach(icon=>{
    const item=button(icon.glyph||icon.label,()=>onTap(icon.id),false);
    item.dataset.iconId=icon.id;
    item.setAttribute('aria-label',(icon.label||icon.id)+' 선택');
    item.setAttribute('aria-pressed','false');
    item.title=icon.label||icon.id;
    container.append(item);
  });
}
function initPictureLogin(){
  const details=$('picture-login'),grid=$('picture-catalog'),status=$('picture-sequence'),enter=$('picture-enter'),reset=$('picture-reset'),idInput=$('picture-login-id');
  if(!details||!grid||!status||!enter||!reset||!idInput)return;
  let catalog=null,sequence=[],labels=new Map(),loaded=false,busy=false;
  const length=()=>Number(catalog?.length)||5;
  const summary=()=>sequence.map(id=>labels.get(id)||id).join(' → ');
  function describe(){
    if(!sequence.length)status.textContent='그림을 '+length()+'개 순서대로 골라 주세요.';
    else if(sequence.length<length())status.textContent=summary()+' · '+(length()-sequence.length)+'개 더 골라 주세요.';
    else status.textContent=summary()+' · 순서를 확인한 뒤 로그인하세요.';
  }
  function sync(){
    for(const item of grid.children){
      const id=item?.dataset?.iconId;
      if(id)item.setAttribute('aria-pressed',sequence.includes(id)?'true':'false');
    }
  }
  function clearSelection(){sequence=[];sync();describe();}
  function tap(id){
    if(busy||!labels.has(id))return;
    if(sequence.length>=length()){status.textContent='그림을 모두 골랐습니다. 선택을 지우고 다시 골라 주세요.';return;}
    sequence.push(id);sync();describe();
  }
  function loadCatalog(){
    if(loaded)return;
    loaded=true;
    grid.replaceChildren(el('p','그림 목록을 불러오는 중이에요.',{className:'muted'}));
    api('picture-catalog').then(data=>{
      catalog=data;labels=new Map();
      (data.icons||[]).forEach(icon=>labels.set(icon.id,icon.label||icon.id));
      renderPictureButtons(grid,catalog,tap);describe();
    }).catch(error=>{
      loaded=false;
      grid.replaceChildren(el('p','그림 목록을 불러오지 못했습니다. '+error.message,{className:'error'}));
      grid.append(button('그림 목록 다시 불러오기',loadCatalog,true));
    });
  }
  enter.onclick=async()=>{
    if(busy)return;
    const login=(idInput.value||'').trim();
    if(!login){showError(new Error('학생 ID를 입력해 주세요.'));idInput.focus?.();return;}
    if(!catalog){showError(new Error('그림 목록을 아직 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.'));return;}
    if(sequence.length!==length()){showError(new Error('그림을 '+length()+'개 순서대로 골라 주세요.'));return;}
    busy=true;enter.disabled=true;
    const begun=typeof performance!=='undefined'?performance.now():null;
    try{
      const authenticated=await api('picture-login',{login,sequence:sequence.slice()});
      idInput.value='';clearSelection();
      await acceptLogin(authenticated,begun);
    }catch(error){showError(error);}
    finally{busy=false;enter.disabled=false;}
  };
  reset.onclick=()=>{if(!busy)clearSelection();};
  // The cloud build unhides this panel after it enables cloud mode. Loading on
  // first open keeps the local build from requesting a cloud-only route.
  details.ontoggle=()=>{if(details.open)loadCatalog();};
}
// Easier student sign-in: tap a remembered ID, then tap the code on a big
// keypad. Only login IDs are remembered on the device; codes never are.
const REMEMBERED_LOGINS_KEY='tg3_student_logins',REMEMBERED_LOGINS_MAX=6;
function rememberedLogins(){
  try{const list=JSON.parse(localStorage.getItem(REMEMBERED_LOGINS_KEY)||'[]');return Array.isArray(list)?list.filter(x=>typeof x==='string'&&x&&x.length<=80).slice(0,REMEMBERED_LOGINS_MAX):[];}
  catch{return [];}
}
function saveRememberedLogins(list){
  try{if(list.length)localStorage.setItem(REMEMBERED_LOGINS_KEY,JSON.stringify(list.slice(0,REMEMBERED_LOGINS_MAX)));else localStorage.removeItem(REMEMBERED_LOGINS_KEY);}catch{}
}
function rememberLogin(login){if(login)saveRememberedLogins([login,...rememberedLogins().filter(x=>x!==login)]);}
function forgetLogin(login){saveRememberedLogins(rememberedLogins().filter(x=>x!==login));}
let studentLoginRemember=null,studentLoginParts=null,classSignin=null;
function initStudentLoginHelpers(){
  if(role!=='student')return;
  const form=$('login-form');
  const idInput=form?.querySelector?.('input[name=login]'),codeInput=form?.querySelector?.('input[name=password]');
  if(!idInput||!codeInput||typeof form.before!=='function'||typeof form.after!=='function')return;
  codeInput.setAttribute('inputmode','numeric');
  const who=el('div',null,{className:'login-who',id:'remembered-logins'});
  const keypad=el('div',null,{className:'code-keypad',id:'code-keypad'});
  keypad.setAttribute('role','group');keypad.setAttribute('aria-label','접속 코드 숫자판');
  const keep=document.createElement('input');keep.type='checkbox';keep.id='remember-login';keep.checked=true;
  const keepLabel=el('label',null,{className:'login-remember'});keepLabel.append(keep,document.createTextNode(' 이 기기에서 내 ID 기억하기'));
  studentLoginRemember=()=>keep.checked;
  const submitIfReady=()=>{
    // Cloud access codes are exactly six digits, so the sixth tap signs in.
    if(!isCloudMode()||!/^[0-9]{6}$/.test(codeInput.value))return;
    if(classSignin?.ready())classSignin.submit();
    else if(idInput.value.trim())form.requestSubmit?.();
  };
  const press=digit=>{
    if(isCloudMode()&&codeInput.value.length>=6)return;
    codeInput.value+=digit;submitIfReady();
  };
  for(const key of ['1','2','3','4','5','6','7','8','9','back','0','clear']){
    const label=key==='back'?'⌫':key==='clear'?'모두 지우기':key;
    const b=button(label,()=>{
      if(key==='back')codeInput.value=codeInput.value.slice(0,-1);
      else if(key==='clear')codeInput.value='';
      else press(key);
    },key==='back'||key==='clear');
    b.type='button';b.className=(b.className?b.className+' ':'')+'code-key';
    if(key==='back')b.setAttribute('aria-label','한 글자 지우기');
    keypad.append(b);
  }
  codeInput.oninput=submitIfReady;
  function pick(login){
    idInput.value=login;
    for(const chip of who.querySelectorAll('.login-who-name'))chip.setAttribute('aria-pressed',chip.dataset.login===login?'true':'false');
    codeInput.value='';keypad.scrollIntoView?.({block:'center',behavior:'smooth'});
  }
  function drawWho(){
    const list=rememberedLogins();
    who.replaceChildren();who.hidden=!list.length;
    if(!list.length)return;
    who.append(el('p','누구인가요? 내 ID를 누르세요.',{className:'login-who-title'}));
    const row=el('div',null,{className:'login-who-list'});
    for(const login of list){
      const item=el('div',null,{className:'login-who-item'});
      const chip=button(login,()=>pick(login),true);chip.type='button';chip.className=(chip.className?chip.className+' ':'')+'login-who-name';
      chip.dataset.login=login;chip.setAttribute('aria-pressed',idInput.value===login?'true':'false');
      const remove=button('×',()=>{forgetLogin(login);if(idInput.value===login)idInput.value='';drawWho();},true);
      remove.type='button';remove.className=(remove.className?remove.className+' ':'')+'login-who-forget';remove.setAttribute('aria-label',login+' 기억 지우기');
      item.append(chip,remove);row.append(item);
    }
    who.append(row);
  }
  drawWho();
  form.before(who);form.after(keypad,keepLabel);
  studentLoginParts={form,idInput,codeInput,who,keypad,keepLabel};
}
// Class sign-in (cloud only): a classroom device remembers the class link;
// students tap their number, then the 6-digit code. Only numbers are shown.
const CLASS_LINK_KEY='tg3_class_link';
function storedClassLink(){try{const t=localStorage.getItem(CLASS_LINK_KEY);return typeof t==='string'&&/^[A-Za-z0-9_-]{16,200}$/.test(t)?t:'';}catch{return '';}}
function initClassSignin(){
  if(role!=='student'||!isCloudMode()||!studentLoginParts)return;
  const {form,idInput,codeInput,who}=studentLoginParts;
  const fromHash=/^#class=([A-Za-z0-9_-]{16,200})$/.exec(location.hash||'');
  if(fromHash){
    try{localStorage.setItem(CLASS_LINK_KEY,fromHash[1]);}catch{}
    try{history.replaceState(null,'',location.pathname+location.search);}catch{}
  }
  const token=fromHash?fromHash[1]:storedClassLink();
  if(!token)return;
  const panel=form.parentElement;
  const box=el('section',null,{className:'class-signin',id:'class-signin'});
  box.setAttribute('aria-label','우리 반 번호로 로그인');
  const status=el('p','',{className:'class-signin-status'});status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  let selected=null,busy=false,active=false;
  // Two screens: first only the number tiles, then only the code keypad.
  const setStep=step=>{
    panel?.classList?.toggle('class-step-number',active&&step==='number');
    panel?.classList?.toggle('class-step-code',active&&step==='code');
  };
  const setMode=on=>{
    active=on;panel?.classList?.toggle('is-class-mode',on);
    idInput.required=!on;box.hidden=!on;
    if(!on)selected=null;
    setStep(on&&selected?'code':'number');
  };
  const numberView=el('div',null,{className:'class-number-view'});
  const codeView=el('div',null,{className:'class-code-view'});
  const codeTitle=el('p','',{className:'class-code-title'});
  const again=button('← 번호 다시 고르기',()=>{
    selected=null;codeInput.value='';status.textContent='';
    for(const b of box.querySelectorAll('.class-number'))b.setAttribute('aria-pressed','false');
    setStep('number');scrollTo?.(0,0);
  },true);again.type='button';again.className+=' class-code-again';
  codeView.append(again,codeTitle,status);
  const leave=button('학생 ID로 로그인하기',()=>{setMode(false);who.hidden=!who.children.length;idInput.focus?.();},true);
  const back=button('번호로 로그인하기',()=>{setMode(true);},true);back.type='button';back.className+=' class-signin-return';back.hidden=true;
  const forget=button('이 기기에서 반 연결 끊기',async()=>{
    if(!await appConfirm('이 기기에서 우리 반 번호 화면을 지울까요? 학생 ID와 접속 코드로는 계속 로그인할 수 있습니다.',{okLabel:'연결 끊기',danger:true}))return;
    try{localStorage.removeItem(CLASS_LINK_KEY);}catch{}
    setMode(false);box.remove();back.remove();classSignin=null;
  },true);
  leave.onclick=(o=>()=>{o();back.hidden=false;})(leave.onclick);
  back.onclick=(o=>()=>{o();back.hidden=true;})(back.onclick);
  function choose(student,tile){
    selected=student;
    for(const b of box.querySelectorAll('.class-number'))b.setAttribute('aria-pressed',b===tile?'true':'false');
    codeInput.value='';codeTitle.textContent=student.number+'번';status.textContent='접속 코드 6자리를 누르세요.';
    setStep('code');
    // Keep the on-screen keypad in view; focusing the field would open the
    // device keyboard on tablets, which is what this flow avoids.
    codeView.scrollIntoView?.({block:'start',behavior:'smooth'});
  }
  async function submit(){
    if(busy||!selected)return;
    if(!/^[0-9]{6}$/.test(codeInput.value)){status.textContent='접속 코드 6자리를 눌러 주세요.';return;}
    busy=true;const begun=typeof performance!=='undefined'?performance.now():null;
    try{
      const authenticated=await api('class-login',{token,key:selected.key,code:codeInput.value});
      codeInput.value='';await acceptLogin(authenticated,begun);
    }catch(error){
      codeInput.value='';status.textContent='번호나 접속 코드를 확인하고 다시 눌러 주세요.';
      if(error.code==='CLASS_LINK_INVALID'){try{localStorage.removeItem(CLASS_LINK_KEY);}catch{}setMode(false);box.remove();}
      showError(error);
    }finally{busy=false;}
  }
  classSignin={ready:()=>active&&!!selected,submit,active:()=>active};
  box.append(el('p','우리 반 번호를 불러오는 중이에요.',{className:'muted'}));
  panel?.insertBefore?.(box,who);who.after?.(back);
  setMode(true);
  api('class-roster',{token}).then(data=>{
    const students=Array.isArray(data?.students)?data.students:[];
    box.replaceChildren(numberView,codeView);
    numberView.append(el('p',(data.class_name?data.class_name+' · ':'')+'내 번호를 누르세요.',{className:'class-signin-title'}));
    const grid=el('div',null,{className:'class-number-grid'});
    students.forEach((student,index)=>{
      const label=student.number||String(index+1);
      const tile=button(label,()=>choose({...student,number:label},tile),true);
      tile.type='button';tile.className+=' class-number';tile.setAttribute('aria-label',label+'번');tile.setAttribute('aria-pressed','false');
      grid.append(tile);
    });
    if(!students.length)grid.append(el('p','아직 반에 등록된 학생이 없어요. 선생님께 알려 주세요.',{className:'muted'}));
    numberView.append(grid);
    const tools=el('div',null,{className:'class-signin-tools'});tools.append(leave,forget);numberView.append(tools);
  }).catch(error=>{
    if(error.code==='CLASS_LINK_INVALID'){try{localStorage.removeItem(CLASS_LINK_KEY);}catch{}}
    setMode(false);box.remove();classSignin=null;
    notice(error.message||'우리 반 번호를 불러오지 못했습니다.',true);
  });
}
// Printable sign-in cards: one small card per student with the class, number,
// name and 6-digit code, laid out to cut apart. Teacher-only, owner-checked.
function formatAccessCode(code){return /^[0-9]{6}$/.test(code||'')?code.slice(0,3)+' '+code.slice(3):code||'';}
async function showCodeCards(classId){
  const data=await api('account',{action:'view-class-codes',class_id:classId});
  const cards=Array.isArray(data?.cards)?data.cards:[];
  document.getElementById('code-card-overlay')?.remove();
  const overlay=el('div',null,{className:'code-card-overlay',id:'code-card-overlay'});
  overlay.setAttribute('role','dialog');overlay.setAttribute('aria-modal','true');overlay.setAttribute('aria-label','접속 코드 카드');
  const bar=el('div',null,{className:'code-card-bar'});
  const close=()=>{overlay.remove();document.body.classList.remove('print-code-cards');};
  const missing=cards.filter(c=>c.reset_required).length;
  bar.append(el('strong',(data.class_name||'우리 반')+' 접속 코드 카드 '+cards.length+'장'),
    el('span',missing?'코드를 확인할 수 없는 학생 '+missing+'명은 "접속 코드 재설정" 후 다시 인쇄하세요.':'인쇄한 뒤 선을 따라 잘라 학생에게 한 장씩 나눠 주세요.',{className:'muted'}),
    button('인쇄',()=>{document.body.classList.add('print-code-cards');window.print?.();}),
    button('닫기',close,true));
  const sheet=el('div',null,{className:'code-card-sheet'});
  for(const c of cards){
    const card=el('section',null,{className:'code-card'});
    card.append(el('p',(data.class_name||'')+' · 생각쑥쑥 로그인 카드',{className:'code-card-class'}),
      el('p',(c.number||'-')+'번',{className:'code-card-number'}),
      el('p',c.name||'',{className:'code-card-name'}),
      el('p','접속 코드',{className:'code-card-label'}),
      el('p',c.reset_required?'재설정 필요':formatAccessCode(c.code),{className:'code-card-code'}),
      el('p','학생 ID: '+(c.login||''),{className:'code-card-login'}),
      el('p','코드는 친구에게 보여 주지 마세요.',{className:'code-card-note'}));
    sheet.append(card);
  }
  if(!cards.length)sheet.append(el('p','등록된 학생이 없습니다.',{className:'muted'}));
  overlay.append(bar,sheet);
  window.addEventListener?.('afterprint',()=>document.body.classList.remove('print-code-cards'),{once:true});
  document.body.append(overlay);
  bar.querySelector('button')?.focus?.();
}
async function studentPicturePasswordView(parent){
  await leaveCurrentView();
  parent.replaceChildren();
  if(!isCloudMode()){
    parent.append(el('p','그림 비밀번호 설정은 클라우드 학생 화면에서 사용할 수 있습니다.',{className:'muted'}));
    return;
  }
  // The screen lives in essay-picture-password.js; it only gets what it uses.
  const screen=mountPicturePasswordScreen(parent,{api,notice,showError,goHome:()=>render('student-home'),
    ui:{el,button,card,renderPictureButtons}});
  cleanup=screen.dispose;
  await screen.ready;
}
async function render(view=currentView) {
  // MENU-M5: online, the template list lives in the '수업 설계' screen (tab '템플릿에서 시작').
  if(role==='teacher'&&view==='templates'&&typeof coursesView==='function'&&typeof requestCourseTab==='function'){requestCourseTab('templates');view='courses';}
  // MENU-M11: remember whether this redraws the same screen (before currentView changes), so the '과제' screen keeps its tab.
  assignmentRedraw = view==='assignments' && currentView==='assignments';
  await leaveCurrentView(); currentView=view;
  if(role==='teacher'){
    if(typeof writeTeacherStayView==='function')writeTeacherStayView(view);
    setNavContextForView(view);
    if(Date.now() - teacherReadinessAt > 15000) loadTeacherReadiness();
  }
  else if(role==='student') setNavContext('내 수업',view==='calendar'?'주간 일정':view==='student-courses'?'수업·차시':'과제 목록');
  renderPrimaryNav();
  const root=$('workspace'); root.replaceChildren();
  if(role==='student'&&view==='student-start'){studentStart(root);return;}
  if(role==='student'&&view==='student-settings'){studentSettings(root);return;}
  if(role==='student') {
    const context=el('div',null,{className:'page-context student-context'});
    context.append(el('span',navContext.group),el('span','/',{className:'context-separator'}),el('strong',navContext.label));
    root.append(context);
    if(view==='calendar') weeklyCalendarView(root).catch(showError);
    else if(view==='student-courses') studentCoursesView(root).catch(showError);
    else studentHome(root);
    return;
  }
  root.append(buildWorkspaceToolbar());
  const layout=el('div',null,{className:'layout'}),content=el('div',null,{className:'workspace-content'});
  add(layout,content);root.append(layout);
  document.body?.classList?.toggle('teacher-work-view', role==='teacher' && ['classes','problems','assignments','tasks','records','setup','coteachers'].includes(view));
  // Sub-menu screens get the app shell (pill top nav, tinted canvas, glass panels).
  document.body?.classList?.toggle('teacher-app-view', role==='teacher' && !!view && view!=='dashboard');
  return Promise.resolve(({dashboard:dashboard,classes:classView,problems:problemView,assignments:assignmentHubView,calendar:weeklyCalendarView,diagnostics:typeof classroomDiagnosisView==='function'?classroomDiagnosisView:recordsView,statistics:typeof statisticsView==='function'?statisticsView:recordsView,videos:typeof videoActivityView==='function'?videoActivityView:recordsView,records:recordsView,setup:typeof onboardingView==='function'?onboardingView:recordsView,coteachers:parent=>{classManageRequest='coteachers';return classView(parent);},curriculum:typeof curriculumView==='function'?curriculumView:recordsView,templates:typeof lessonTemplatesView==='function'?lessonTemplatesView:recordsView,courses:typeof coursesView==='function'?coursesView:recordsView,stage4:typeof stage4View==='function'?stage4View:recordsView,tasks:assignmentGeneralTabView,notices:typeof announcementsView==='function'?announcementsView:recordsView}[view] || dashboard)(content)).catch(showError);
}
// First screen after teacher login: copy for each menu group's section in the hero.
const TEACHER_HERO_COPY = {
  live:'수업 시간에 바로 꺼내 쓰는 시간표·생각 모으기·영상·게임 도구예요.',
  learn:'과제를 내고, 제출을 확인하고, 채점과 피드백 공개까지 이어서 해요.',
  prepare:'교육과정 자료, 문항, 탐구 활동과 수업 설계를 순서대로 준비해요.',
  class:'학생 명단과 접속 코드, 보호자 연결, 출결과 마음 체크인을 관리해요.',
  records:'학습 결과와 성장 기록을 모아 생기부 문안까지 정리해요.',
  settings:'계정과 알림, AI 연결, 백업을 한곳에서 정해요.'
};
function teacherHeroOpen(item, group){
  if(item.href) return navigateTo(item.href);
  if(item.view) return render(item.view);
  if(item.utility) return openUtilityPanel(item.utility, group.label, item.label);
}
// Layout follows the Dimension video: a full-screen dusk sky, a fixed left column
// (intro + numbered rows) and a right column that scrolls through one window per group.
// The rows follow the scroll; the menu bar floats at the bottom and hides while scrolling down.
function teacherSiteHero(parent){
  const groups = (arrangeTeacherNav(teacherNavGroups()) || []).filter(group => Array.isArray(group.items) && group.items.length);
  let stats = {}, active = -1, timer = null, lastY = 0, frame = 0, observer = null;
  const hero = el('section', null, {className:'teacher-site-hero'});
  hero.setAttribute('aria-labelledby', 'teacher-hero-title');
  const sky = el('div', null, {className:'teacher-hero-sky'});
  sky.setAttribute('aria-hidden', 'true');
  const left = el('div', null, {className:'teacher-hero-left'});
  const right = el('div', null, {className:'teacher-hero-right'});
  const intro = el('div', null, {className:'teacher-hero-intro'});
  intro.append(el('p', '교사 배움터', {className:'teacher-hero-eyebrow'}),
    el('h2', '오늘 수업, 여기서 시작해요', {id:'teacher-hero-title', className:'teacher-hero-title'}));
  const bullets = el('ul', null, {className:'teacher-hero-bullets'});
  ['학급·과제·채점을 한 화면에서 이어서 처리해요', '학생 제출과 도움 요청을 바로 확인해요', 'AI 피드백은 선생님이 확인한 뒤에 공개돼요']
    .forEach(text => bullets.append(el('li', text)));
  const pills = el('div', null, {className:'teacher-hero-pills'});
  const pill = (label, view, solid) => {
    const b = button(label, () => openTeacherView(label, view), !solid);
    b.className = 'teacher-hero-pill' + (solid ? ' is-solid' : '');
    return b;
  };
  pills.append(pill('과제 내기·채점', 'assignments', true), pill('학생 명단', 'classes', false));
  intro.append(bullets, pills);
  const rowsNav = el('nav', null, {className:'teacher-hero-rows-nav'});
  rowsNav.setAttribute('aria-label', '생각쑥쑥이 맡는 일');
  const rows = el('div', null, {className:'teacher-hero-rows'});
  rowsNav.append(el('p', '생각쑥쑥이 맡는 일', {className:'teacher-hero-rows-title'}), rows);
  left.append(intro, rowsNav);

  const ruler = el('div', null, {className:'teacher-hero-ruler'});
  ruler.setAttribute('aria-hidden', 'true');
  const top = el('div', null, {className:'teacher-hero-top'});
  const clock = el('span', '', {className:'teacher-hero-clock'});
  const status = el('button', '', {type:'button', className:'teacher-hero-status'});
  status.setAttribute('aria-live', 'polite');
  status.onclick = () => Promise.resolve().then(() => openTeacherView('과제 내기·채점', 'assignments')).catch(showError);
  top.append(clock, status);
  const picker = document.querySelector?.('#workspace .workspace-toolbar .class-picker');
  if(picker) top.append(picker);
  const panel = el('div', null, {className:'teacher-hero-panel', id:'teacher-hero-panel'});
  const more = el('div', null, {className:'teacher-hero-more', id:'teacher-hero-more'});
  right.append(ruler, top, panel);
  hero.append(sky, left, right);
  parent.append(hero);

  const number = value => Number(value || 0).toLocaleString('ko-KR');
  function badgeFor(item){
    if(item.view === 'assignments') return stats.pending || 0;
    if(item.view === 'calendar') return stats.scheduled || 0;
    return 0;
  }
  function linesFor(group){
    const known = stats.loaded;
    const pending = known ? number(stats.pending) + '건' : '확인 중';
    const missing = known ? number(stats.missing) + '건' : '확인 중';
    return ({
      live:[['진행 중 과제', number(stats.active) + '개'], ['배포 예정', number(stats.scheduled) + '개']],
      learn:[['진행 중 과제', number(stats.active) + '개'], ['채점 대기', pending], ['미제출', missing]],
      prepare:[['문제은행 문항', stats.problems === null || stats.problems === undefined ? '—' : number(stats.problems) + '개']],
      class:[['접근 가능한 학급', number(stats.classes) + '개'], ['고유 학생', known ? number(stats.students) + '명' : '확인 중']],
      records:[['마감된 과제', number(stats.closed) + '개'], ['진행 중 과제', number(stats.active) + '개']],
      settings:[['처음 설정', stats.setupDone ? '완료' : '이어서 하기']]
    })[group.id] || [['메뉴', number(group.items.length) + '개']];
  }
  function paintWindow(group, win){
    const dock = el('div', null, {className:'teacher-hero-dock'});
    group.items.forEach(item => {
      const tool = el('button', null, {type:'button', className:'teacher-hero-dock-item'});
      tool.setAttribute('aria-label', item.label + (item.description ? ' — ' + item.description : ''));
      tool.title = item.description || item.label;
      tool.append(el('span', Array.from(item.label)[0] || '·', {className:'teacher-hero-dock-icon'}), el('span', item.label, {className:'teacher-hero-dock-label'}));
      const gate = teacherItemGate(item);
      const count = badgeFor(item);
      if(gate.state === 'locked'){
        tool.classList.add('is-locked');
        tool.setAttribute('aria-disabled', 'true');
        tool.title = '잠김 · ' + gate.reason;
        tool.append(el('span', '잠김', {className:'teacher-hero-badge'}));
      } else if(count > 0) tool.append(el('span', count > 99 ? '99+' : String(count), {className:'teacher-hero-badge'}));
      tool.onclick = () => Promise.resolve().then(() => openTeacherItem(item, group)).catch(showError);
      dock.append(tool);
    });
    const summary = el('div', null, {className:'teacher-hero-card'});
    linesFor(group).forEach(([label, value]) => {
      const line = el('p', null, {className:'teacher-hero-line'});
      line.append(el('span', label), el('strong', value));
      summary.append(line);
    });
    win.replaceChildren(dock, summary);
  }
  // One section per menu group, then the program overview the rest of the dashboard fills.
  // The program overview (`more`) comes first; the group intros sit in one closed fold below it.
  const groupsFold = el('details', null, {className:'teacher-hero-groups'});
  groupsFold.append(el('summary', '메뉴별 바로가기', {className:'teacher-hero-groups-summary'}));
  const sections = groups.map((group, index) => {
    const section = el('article', null, {className:'teacher-hero-section', id:`teacher-hero-section-${group.id}`});
    section.setAttribute('aria-labelledby', `teacher-hero-section-title-${group.id}`);
    const win = el('div', null, {className:'teacher-hero-window'});
    section.append(el('p', group.label, {className:'teacher-hero-demo-eyebrow'}),
      el('h3', group.label, {id:`teacher-hero-section-title-${group.id}`, className:'teacher-hero-demo-title'}),
      el('p', TEACHER_HERO_COPY[group.id] || '', {className:'teacher-hero-demo-desc'}), win);
    groupsFold.append(section);
    return {section, win, group};
  });
  panel.append(more, groupsFold);
  const targets = [more].concat(sections.map(entry => entry.section));
  const labels = ['지금 할 일'].concat(groups.map(group => group.label));
  const rowButtons = labels.map((label, index) => {
    const row = el('button', null, {type:'button', className:'teacher-hero-row', id:`teacher-hero-row-${index ? groups[index - 1].id : 'more'}`});
    row.setAttribute('aria-controls', targets[index].id);
    row.append(el('span', label, {className:'teacher-hero-row-label'}));
    row.onclick = () => {
      if(index > 0) groupsFold.open = true;
      const reduce = typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      targets[index].scrollIntoView?.({behavior: reduce ? 'auto' : 'smooth', block:'start'});
    };
    rows.append(row);
    return row;
  });

  function paintStatus(){
    const parts = [stats.active ? `진행 중 과제 ${number(stats.active)}개` : '진행 중 과제 없음'];
    if(stats.loaded && stats.pending) parts.push(`채점 대기 ${number(stats.pending)}건`);
    status.textContent = parts.join(' · ') + ' →';
    status.className = 'teacher-hero-status' + (stats.active ? ' is-live' : '');
  }
  function paintWindows(){ sections.forEach(entry => paintWindow(entry.group, entry.win)); }
  function setActive(index){
    if(index === active) return;
    active = index;
    rowButtons.forEach((row, i) => {
      row.className = 'teacher-hero-row' + (i === index ? ' is-active' : '');
      row.setAttribute('aria-current', i === index ? 'true' : 'false');
    });
  }
  // The row whose section crosses a line a third of the way down the screen is the active one.
  function onScroll(){
    frame = 0;
    if(typeof window === 'undefined') return;
    const line = window.innerHeight * 0.35;
    let index = 0;
    // A group inside the closed fold has no box; it is never the active one.
    targets.forEach((target, i) => {
      if(!target.getBoundingClientRect) return;
      const rect = target.getBoundingClientRect();
      if(rect.height > 0 && rect.top <= line) index = i;
    });
    setActive(index);
    const box = hero.getBoundingClientRect ? hero.getBoundingClientRect() : null;
    if(box && hero.style){
      const travel = Math.max(1, box.height - window.innerHeight);
      hero.style.setProperty('--night', Math.min(1, Math.max(0, -box.top / travel)).toFixed(3));
    }
    const y = window.scrollY || 0;
    document.body?.classList?.toggle('teacher-dock-hidden', y > 40 && y > lastY);
    lastY = y;
  }
  const schedule = () => {
    if(frame) return;
    frame = typeof requestAnimationFrame === 'function' ? requestAnimationFrame(onScroll) : (onScroll(), 0);
  };
  function tick(){
    const now = new Date();
    clock.textContent = now.toLocaleTimeString('ko-KR', {hour:'numeric', minute:'2-digit'});
    clock.setAttribute('aria-label', '현재 시각 ' + clock.textContent);
  }
  tick();
  if(typeof setInterval === 'function') timer = setInterval(tick, 30000);
  paintStatus();
  paintWindows();
  setActive(0);
  if(typeof IntersectionObserver === 'function'){
    observer = new IntersectionObserver(entries => entries.forEach(entry => {
      if(entry.isIntersecting){ entry.target.classList.add('is-in'); observer.unobserve(entry.target); }
    }), {threshold:0.15});
    targets.forEach(target => observer.observe(target));
  } else targets.forEach(target => target.classList?.add('is-in'));
  if(typeof window !== 'undefined' && window.addEventListener){
    window.addEventListener('scroll', schedule, {passive:true});
    window.addEventListener('resize', schedule);
  }
  if(typeof requestAnimationFrame === 'function') requestAnimationFrame(onScroll);
  document.body?.classList?.add('teacher-dock');
  return {
    more,
    update(next){ stats = {...stats, ...next}; paintStatus(); paintWindows(); },
    stop(){
      if(timer) clearInterval(timer);
      if(frame && typeof cancelAnimationFrame === 'function') cancelAnimationFrame(frame);
      observer?.disconnect();
      if(typeof window !== 'undefined' && window.removeEventListener){
        window.removeEventListener('scroll', schedule);
        window.removeEventListener('resize', schedule);
      }
      document.body?.classList?.remove('teacher-dock', 'teacher-dock-hidden');
    }
  };
}
// m9: '오늘' 화면 위쪽의 띠. 진행 중인 탐구 활동으로 바로 간다. 교사에게만, 읽기에 실패하면 아무것도 그리지 않는다.
async function openInquiryActivityFromToday(activityId){
  const found = findTeacherNavTarget('u:inquiry');
  if(!found) return;
  inquiryStartActivityId = typeof activityId === 'string' && /^[A-Za-z0-9_-]+$/.test(activityId) ? activityId : '';
  try { await openUtilityPanel('inquiry', found.group.label, found.item.label); }
  finally { inquiryStartActivityId = ''; }
}
function showInquiryLiveBanners(anchor, isStopped){
  if(role !== 'teacher' || !anchor || typeof fetch !== 'function') return;
  if(teacherReadiness.loaded && teacherReadiness.inquiry === false) return;
  Promise.resolve().then(() => fetch('/api/inquiry/activities', {cache:'no-store'})).then(response => response && response.ok ? response.json() : null).then(items => {
    if((isStopped && isStopped()) || !Array.isArray(items) || !anchor.parentNode) return;
    const live = items.filter(item => item && item.status === 'in_progress');
    if(!live.length || !findTeacherNavTarget('u:inquiry')) return;
    const mine = live.filter(item => item.class_id === classId), others = live.filter(item => item.class_id !== classId);
    const ordered = mine.concat(others);
    const roomName = item => {
      if(item.class_name) return String(item.class_name);
      const room = (Array.isArray(classes) ? classes : []).find(entry => entry && entry.id === item.class_id);
      return room && room.name ? String(room.name) : '';
    };
    for(const item of ordered.slice(0, 3)){
      const banner = el('div', null, {className:'coteacher-banner inquiry-live-banner', role:'status'});
      const title = String(item.title || '').trim().slice(0, 60) || '이름 없는 활동';
      const room = roomName(item);
      add(banner, el('p', '진행 중인 탐구 활동: ' + title + (room ? ' · ' + room : '')),
        button('탐구실 열기', () => openInquiryActivityFromToday(item.id).catch(showError), true));
      anchor.parentNode.insertBefore(banner, anchor);
    }
    if(ordered.length > 3){
      const more = el('div', null, {className:'coteacher-banner inquiry-live-banner', role:'status'});
      more.append(el('p', '그 밖에 ' + (ordered.length - 3) + '개가 더 진행 중이에요.'));
      anchor.parentNode.insertBefore(more, anchor);
    }
  }).catch(() => {});
}
async function dashboard(parent) {
  let stopped=false;
  document.body?.classList?.add('dashboard-view');
  const hero=role==='teacher'?teacherSiteHero(parent):null;
  cleanup=()=>{stopped=true;hero?.stop();document.body?.classList?.remove('dashboard-view');};
  if(hero)parent=hero.more;
  const classList=(Array.isArray(classes)?classes:[]).slice();
  const assignmentList=(Array.isArray(assignments)?assignments:[]).slice();
  const activeAssignments=assignmentList.filter(a=>a.state==='active');
  const scheduledCount=assignmentList.filter(a=>a.state==='scheduled').length;
  const closedCount=assignmentList.filter(a=>a.state==='closed'||a.state==='ended').length;
  const problemCount=Array.isArray(problems)?problems.length:null;
  const reports=new Map(), reportErrors=[];
  const actionItems=[];
  const actionErrors={grading:[],missing:[],general:[],peer:[],help:[]};
  let actionFilter='all', actionExpanded=false, actionSortMode='priority';
  const statsByClass=new Map(), statsErrors=[];
  let studentErrors=[];
  const studentsByClass=new Map();
  let studentSortMode='number';
  let memberships=0, uniqueStudents=0;
  const analyzeClasses=classList.filter(c=>c.owner===true||(Array.isArray(c.permissions)&&c.permissions.includes('analyze')));
  let setup=null;
  try{if(typeof teacherSetup!=='undefined')setup=teacherSetup;}catch(error){setup=null;}
  hero?.update({classes:classList.length,active:activeAssignments.length,scheduled:scheduledCount,closed:closedCount,problems:problemCount,setupDone:!setup||setup.completed===true});

  if(setup&&setup.completed!==true){
    const callout=el('section',null,{className:'setup-callout'});
    callout.append(el('h2','운영 설정이 아직 끝나지 않았어요'),el('p','기기·학교망 확인, 개인정보 처리, AI 연결을 정해 두면 수업 준비가 편해집니다. 지금 하지 않아도 앱은 그대로 쓸 수 있어요.'),button('설정 이어서 하기',()=>render('setup'),true));
    parent.append(callout);
  }

  const intro=el('section',null,{className:'dashboard-intro'});
  intro.setAttribute('aria-labelledby','dashboard-overview-title');
  const title=el('h2','프로그램 전체 현황',{id:'dashboard-overview-title',className:'dashboard-title'});
  const scope=el('p','접근 가능한 학급 범위를 확인하는 중입니다.',{className:'dashboard-scope'});
  scope.setAttribute('role','status');
  const scopeNote=el('p','이 요약은 상단에서 선택한 학급만이 아니라 내가 접근할 수 있는 활성 학급 전체를 기준으로 합니다.',{className:'dashboard-intro-note'});
  const introActions=el('div',null,{className:'dashboard-intro-actions'});
  const toolkitAction=button('수업 도구',async()=>{
    try{
      const toolkit=window.EssayToolkit;
      if(toolkit?.ready)await toolkit.ready;
      if(toolkit&&!$('toolkit-panel-overlay')&&typeof toolkit._init==='function'){
        const initialized=await toolkit._init();
        if(!initialized){notice('수업 도구를 불러오지 못했습니다. 화면을 새로고침한 뒤 다시 시도해 주세요.',true);return;}
      }
      if(toolkit?.open)return toolkit.open();
      const launcher=$('toolkit-launcher');
      if(launcher){launcher.click();return;}
      notice('수업 도구를 불러오지 못했습니다. 화면을 새로고침한 뒤 다시 시도해 주세요.',true);
    }catch(error){showError(error);}
  },true);
  toolkitAction.className='secondary dashboard-toolkit-action';
  toolkitAction.setAttribute('aria-label','공통 수업 도구 열기');
  introActions.append(toolkitAction,button('현황 새로고침',async()=>{
    await refresh();
    if(typeof onboardingView==='function')teacherSetup=await api('teacher-setup');
    await render('dashboard');
  },true));
  const introDetails=el('details',null,{className:'dashboard-intro-details'});
  introDetails.append(el('summary','집계 기준'),scopeNote);
  const introMain=el('div',null,{className:'dashboard-intro-main'});
  introMain.append(el('p','교사 대시보드',{className:'eyebrow'}),title,scope,introActions,introDetails);
  const introChart=el('div',null,{className:'dashboard-intro-chart'});
  introChart.hidden=true;
  intro.append(introMain,introChart);
  parent.append(intro);

  function dashboardNote(host, summary, detail) {
    let head=Array.from(host.children||[]).find(node=>node&&String(node.className||'').split(' ').includes('dashboard-card-head'));
    if(!head){head=el('div',null,{className:'dashboard-card-head'});host.append(head);}
    head.append(el('p',summary,{className:'dashboard-section-note dashboard-section-summary'}));
    const fold=el('details',null,{className:'dashboard-section-details'});
    fold.append(el('summary','자세히'),el('p',detail,{className:'dashboard-section-note'}));
    head.append(fold);
  }

  const summaryCard=card(parent,'핵심 요약');
  summaryCard.className='card dashboard-summary-card';
  const summaryBody=el('div');summaryCard.append(summaryBody);

  const actionCard=card(parent,'지금 처리할 일','01 · 처리 대기열');
  dashboardNote(actionCard,'처리할 일과 도움 요청을 모았습니다.','현재 진행 중인 서술형 과제와 게시된 일반 과제에서 교사가 처리할 수 있는 항목, 그리고 학급별 도움 요청을 한 목록에 모았습니다. 과제 마감일과 교사가 처리하지 못한 채 기다린 시간은 서로 다른 기준이므로 각각 따로 표시하며, 정렬 기준도 선택할 수 있습니다. 도움 요청은 요청 학생·활동·요청 시각·처리 상태를 표시하고 이 화면에서 확인·지원 완료로 처리할 수 있습니다.');
  const actionBody=el('div');actionBody.setAttribute('aria-live','polite');actionCard.append(actionBody);
  // In the teacher hero the to-do card leads, so it is inside the first screen (the intro and summary follow it).
  if(hero)parent.prepend(actionCard);
  // m9: 수업 열고 마치기. 처리 대기열 바로 다음에 둔다. 교사에게만 보이고, 기다리지 않는다.
  if(role==='teacher'&&typeof lessonRunSection==='function'){
    const lessonCard=card(parent,'수업 열고 마치기','오늘 · 수업');
    const lessonBody=el('div');lessonCard.append(lessonBody);
    if(hero){parent.prepend(lessonCard);parent.prepend(actionCard);}
    try{Promise.resolve(lessonRunSection(lessonBody)).catch(()=>{});}catch(error){}
  }
  // z6: 받은 공동 교사 초대가 있을 때만 처리 대기열 위에 한 줄 띠를 둔다. 실패하면 조용히 숨긴다.
  if(role==='teacher'&&isCloudMode()){
    api('my-class-invites').then(invites=>{
      if(stopped||!Array.isArray(invites)||!invites.length||!actionCard.parentNode)return;
      const banner=el('div',null,{className:'coteacher-banner',role:'status'});
      add(banner,el('p','공동 교사 초대 '+invites.length+'건이 있습니다.'),button('확인하기',()=>render('classes'),true));
      actionCard.parentNode.insertBefore(banner,actionCard);
    }).catch(()=>{});
  }
  showInquiryLiveBanners(actionCard,()=>stopped);
  // z7-start: 보호자 결석·지각·조퇴 알림이 확인을 기다릴 때만, 위쪽에서 고른 학급 하나만 불러 한 줄 띠를 둔다. 실패하면 조용히 숨긴다.
  if(role==='teacher'&&isCloudMode()&&classId){
    const noticeClassId=classId;
    api('absence-notices?class_id='+encodeURIComponent(noticeClassId)).then(result=>{
      const waiting=Array.isArray(result?.notices)?result.notices.filter(item=>item.status==='submitted').length:0;
      if(stopped||!waiting||noticeClassId!==classId||!actionCard.parentNode)return;
      const banner=el('div',null,{className:'coteacher-banner guardian-notice-banner',role:'status'});
      add(banner,el('p','보호자 결석·지각·조퇴 알림 '+waiting+'건'),button('출결 화면 열기',()=>{for(const group of arrangeTeacherNav(teacherNavGroups())||[]){const entry=(group.items||[]).find(item=>item.utility==='attendance');if(entry)return openUtilityPanel('attendance',group.label,entry.label);}},true));
      actionCard.parentNode.insertBefore(banner,actionCard);
    }).catch(()=>{});
  }
  // z7-end

  const split=el('div',null,{className:'dashboard-split'});
  parent.append(split);
  const assignmentCard=card(split,'과제 진행','02 · 과제');
  dashboardNote(assignmentCard,'제출·채점 현황을 한눈에 봅니다.','현재 제출 가능한 과제만 표시합니다. 제출·미제출은 과제별 대상 명부, 채점 대기는 제출 답안 중 아직 채점 완료·공개되지 않은 답안입니다.');
  const assignmentBody=el('div');assignmentCard.append(assignmentBody);

  const learningCard=card(split,'학습 결과','03 · 결과');
  dashboardNote(learningCard,'확정된 평가의 그룹별 결과입니다.','확정된 평가만 표시합니다. 서버가 같은 문제·평가 방식·루브릭으로 묶은 그룹별 결과이며, 서로 다른 그룹이나 평가 방식을 합산하지 않습니다. 개별 학생 이름과 점수는 개요에 표시하지 않습니다.');
  const learningBody=el('div');learningCard.append(learningBody);

  const readinessCard=card(parent,'처음 설정 남은 일','04 · 설정');
  dashboardNote(readinessCard,'처음 한 번 해 두면 좋은 설정입니다.','선생님이 직접 확인하고 저장한 내용입니다. 학교에서 따로 받아야 하는 승인은 학교 안내를 따라 주세요.');
  const readinessBody=el('div');readinessCard.append(readinessBody);

  const studentCard=card(parent,'학생 현황','06 · 학생');
  studentCard.className+=' dashboard-students-card';
  dashboardNote(studentCard,'선택한 학급 학생별 제출과 도움 요청입니다.','진행 중인 과제 가운데 이 학생이 대상인 과제의 제출 수와, 아직 끝나지 않은(요청·확인함) 도움 요청 수입니다. 점수와 평가 결과는 이 카드에 보이지 않습니다.');
  const studentBody=el('div');studentCard.append(studentBody);

  const featureCard=card(parent,'기능 영역','05 · 바로가기');
  dashboardNote(featureCard,'영역별 자료와 바로가기입니다.','각 영역의 현재 자료·상태와 기존 화면으로 가는 링크입니다. 메뉴 방문이나 메뉴 존재를 사용량으로 계산하지 않습니다.');
  const featureBody=el('div');featureCard.append(featureBody);

  function showLoading(host){
    const p=el('p','불러오는 중입니다.',{className:'dashboard-loading'});
    p.setAttribute('role','status');p.setAttribute('aria-live','polite');
    host.replaceChildren(p);
  }
  function showDashboardError(host,message){
    const p=el('p',message,{className:'dashboard-alert'});
    p.setAttribute('role','alert');host.replaceChildren(p);
  }
  function showEmpty(host,message){
    host.replaceChildren(el('p',message,{className:'dashboard-empty'}));
  }
  [summaryBody,actionBody,assignmentBody,learningBody,readinessBody,studentBody,featureBody].forEach(showLoading);

  const formatNumber=value=>Number(value).toLocaleString('ko-KR');
  const submittedStatus=s=>['submitted','resubmission_complete'].includes(s?.submission_status);
  const reportCounts=report=>{
    const students=Array.isArray(report?.students)?report.students:[];
    let submitted=0,pending=0;
    students.forEach(s=>{
      if(submittedStatus(s)){
        submitted++;
        if(!['graded','published'].includes(s.grading_status))pending++;
      }
    });
    return {total:students.length,submitted,missing:Math.max(0,students.length-submitted),pending};
  };
  function aggregateReports(){
    const result={total:0,submitted:0,missing:0,pending:0,loaded:0,unknown:0};
    activeAssignments.forEach(a=>{
      const report=reports.get(a.id);
      if(!report){result.unknown++;return;}
      const c=reportCounts(report);
      result.total+=c.total;result.submitted+=c.submitted;result.missing+=c.missing;result.pending+=c.pending;result.loaded++;
    });
    return result;
  }
  function openDashboardReport(a){
    setClassId(a.class_id);
    return openReport(parent,a.id);
  }
  function addBarLine(row,label,segments,total,ariaLabel){
    const line=el('span',null,{className:'dashboard-bar-line'});
    line.append(el('span',label,{className:'dashboard-bar-label'}));
    const track=el('span',null,{className:'dashboard-bar-track'});
    track.setAttribute('role','img');track.setAttribute('aria-label',ariaLabel);
    track.setAttribute('title',ariaLabel);
    segments.forEach(([kind,count])=>{
      if(!count||!total)return;
      const part=el('span','',{className:'dashboard-bar-segment dashboard-bar-'+kind});
      part.style.width=(count/total*100)+'%';part.setAttribute('aria-hidden','true');
      track.append(part);
    });
    if(!total||!segments.some(([,count])=>count>0))track.append(el('span','',{className:'dashboard-bar-empty'}));
    line.append(track);row.append(line);
  }
  function resultBar(label,valueText,ratio,ariaLabel){
    const row=el('div',null,{className:'dashboard-result-bar'});
    row.append(el('span',label,{className:'dashboard-result-bar-label'}),el('span',valueText,{className:'dashboard-result-value'}));
    const track=el('span',null,{className:'dashboard-result-track'});
    track.setAttribute('role','progressbar');track.setAttribute('aria-label',ariaLabel);
    track.setAttribute('aria-valuemin','0');track.setAttribute('aria-valuemax','100');
    track.setAttribute('aria-valuenow',String(Math.round(Math.max(0,Math.min(1,ratio))*100)));
    track.setAttribute('aria-valuetext',valueText);
    const fill=el('span','',{className:'dashboard-result-fill'});
    fill.style.width=(Math.max(0,Math.min(1,ratio))*100)+'%';fill.setAttribute('aria-hidden','true');
    track.append(fill);row.append(track);return row;
  }
  function submissionWaffle(aggregate){
    const partialReports=reportErrors.length>0;
    introChart.replaceChildren();
    const hidden=!activeAssignments.length||aggregate.loaded===0||aggregate.total===0;
    introChart.hidden=hidden;
    intro.className='dashboard-intro'+(hidden?' is-chart-hidden':'');
    if(hidden)return;
    const percentMode=aggregate.total>150;
    const cellCount=percentMode?100:aggregate.total;
    const doneCount=percentMode
      ?(aggregate.submitted>0?Math.max(1,Math.round(aggregate.submitted/aggregate.total*100)):0)
      :aggregate.submitted;
    const waffleLabel=`제출 완료 ${formatNumber(aggregate.submitted)}건, 미제출 ${formatNumber(aggregate.missing)}건, 제출 대상 ${formatNumber(aggregate.total)}건`;
    introChart.append(el('p','제출 현황 · 진행 중 과제의 제출 대상',{className:'eyebrow'}));
    const ratio=el('p',null,{className:'dashboard-intro-ratio-row'});
    ratio.append(el('span',formatNumber(aggregate.submitted),{className:'dashboard-intro-ratio'}),el('small','/ '+formatNumber(aggregate.total)+'건 제출 완료'));
    introChart.append(ratio);
    const waffle=el('div',null,{className:'dashboard-waffle'});
    waffle.setAttribute('role','img');
    waffle.setAttribute('aria-label',waffleLabel);
    waffle.setAttribute('title',waffleLabel);
    for(let index=0;index<cellCount;index++){
      const cell=el('span','',{className:'dashboard-waffle-cell '+(index<doneCount?'is-done':'is-miss')});
      cell.setAttribute('aria-hidden','true');
      waffle.append(cell);
    }
    introChart.append(waffle,el('p',`제출 완료 ${formatNumber(aggregate.submitted)} · 미제출 ${formatNumber(aggregate.missing)}`,{className:'dashboard-waffle-legend'}));
    const pendingLabel=`채점 대기 ${formatNumber(aggregate.pending)} / 제출 답안 ${formatNumber(aggregate.submitted)}`;
    introChart.append(el('p',pendingLabel,{className:'dashboard-waffle-meter-label'}));
    const meter=el('div',null,{className:'dashboard-waffle-meter'});
    meter.setAttribute('role','img');
    meter.setAttribute('aria-label',pendingLabel);
    meter.setAttribute('title',pendingLabel);
    const fill=el('span','',{className:'dashboard-waffle-meter-fill'});
    if(aggregate.submitted>0)fill.style.width=aggregate.pending>0?`max(3px, ${Math.min(1,aggregate.pending/aggregate.submitted)*100}%)`:'0%';
    fill.setAttribute('aria-hidden','true');
    meter.append(fill);introChart.append(meter);
    if(percentMode)introChart.append(el('p','한 칸 = 제출 대상의 1%',{className:'dashboard-waffle-caption'}));
    if(aggregate.submitted===0)introChart.append(el('p','제출 답안 없음',{className:'dashboard-waffle-caption'}));
    if(partialReports&&aggregate.loaded>0)introChart.append(el('p','확인된 과제만 포함',{className:'dashboard-waffle-caption'}));
  }
  function renderSummary(){
    const aggregate=aggregateReports();
    const studentKnown=classList.length-studentErrors.length;
    const studentValue=studentKnown===0&&classList.length>0?'—':formatNumber(uniqueStudents);
    const partialStudent=studentErrors.length>0;
    const partialReports=reportErrors.length>0;
    const reportValue=value=>{
      if(activeAssignments.length===0)return '0';
      if(partialReports&&aggregate.loaded===0)return '—';
      return formatNumber(value);
    };
    const grid=el('div',null,{className:'dashboard-summary-grid'});
    const metrics=[
      ['접근 가능한 학급',formatNumber(classList.length),'공동 학급 포함 · 활성 학급','classes'],
      ['고유 학생',studentValue,(memberships?`학급 소속 합계 ${formatNumber(memberships)}명`:'등록된 학생 없음')+(partialStudent?' · 일부 학급 확인 불가':''),'students'],
      ['진행 중 과제',formatNumber(activeAssignments.length),scheduledCount?`배포 예정 ${formatNumber(scheduledCount)}개 별도`:'현재 제출 가능한 과제','active'],
      ['제출 완료',reportValue(aggregate.submitted),aggregate.loaded?`제출 대상 ${formatNumber(aggregate.total)}건 기준`:'제출 대상 집계 없음','submitted'],
      ['미제출',reportValue(aggregate.missing),'진행 중 과제의 제출 대상 기준','missing'],
      ['채점 대기',reportValue(aggregate.pending),'제출 완료 답안 중 미채점','pending']
    ];
    metrics.forEach(([label,value,note,kind])=>{
      const item=el('div',null,{className:'dashboard-metric is-'+kind});
      item.setAttribute('aria-label',label+': '+value+'. '+note);
      item.append(el('span',value,{className:'dashboard-metric-value'}));
      const denominators={submitted:aggregate.total,missing:aggregate.total,pending:aggregate.submitted};
      const numerators={submitted:aggregate.submitted,missing:aggregate.missing,pending:aggregate.pending};
      const denominator=denominators[kind],numerator=numerators[kind];
      if(denominator>0&&value!=='—'){
        const ratio=Math.max(0,Math.min(1,numerator/denominator));
        const meterLabel=kind==='pending'
          ?`채점 대기 ${formatNumber(numerator)}건 / 제출 답안 ${formatNumber(denominator)}건`
          :`${label} ${formatNumber(numerator)}건 / 제출 대상 ${formatNumber(denominator)}건`;
        const meter=el('span',null,{className:'dashboard-metric-meter dashboard-metric-meter-'+kind});
        meter.setAttribute('role','img');
        meter.setAttribute('aria-label',meterLabel);
        meter.setAttribute('title',meterLabel);
        const fill=el('span','',{className:'dashboard-meter-fill'});
        fill.style.width=ratio>0?`max(3px, ${ratio*100}%)`:'0%';
        fill.setAttribute('aria-hidden','true');
        meter.append(fill);item.append(meter);
      }
      item.append(el('span',label,{className:'dashboard-metric-label'}),el('span',note,{className:'dashboard-metric-note'}));
      grid.append(item);
    });
    const summaryCaption=el('p','접근 가능한 학급 전체의 현재 상태입니다. 제출·채점 수치는 진행 중 과제의 제출 대상 명부를 기준으로 계산합니다.',{className:'dashboard-summary-caption'});
    summaryBody.replaceChildren(grid,summaryCaption);
    submissionWaffle(aggregate);
    if(partialReports&&aggregate.loaded>0){
      const warning=el('p','일부 진행 중 과제의 제출 현황을 불러오지 못해 합계는 확인된 과제만 포함합니다.',{className:'dashboard-warning'});
      warning.setAttribute('role','status');summaryBody.append(warning);
    }
    if(partialReports&&aggregate.loaded===0){
      const warning=el('p','진행 중 과제의 제출 현황을 불러오지 못해 제출·미제출·채점 수치를 표시하지 않습니다. 과제 화면에서 다시 확인해 주세요.',{className:'dashboard-warning'});
      warning.setAttribute('role','status');summaryBody.append(warning);
    }
    if(activeAssignments.length&&aggregate.loaded===0&&!partialReports){
      const warning=el('p','진행 중 과제의 제출 현황을 아직 불러오지 못했습니다.',{className:'dashboard-warning'});
      warning.setAttribute('role','status');summaryBody.append(warning);
    }
    if(!classList.length){
      summaryBody.append(el('p','아직 접근 가능한 활성 학급이 없습니다. 학급을 만들고 학생을 등록하면 이 화면에 현황이 표시됩니다.',{className:'dashboard-empty'}));
    }
  }
  function renderAssignments(){
    assignmentBody.replaceChildren();
    if(!activeAssignments.length){
      showEmpty(assignmentBody,'현재 진행 중인 과제가 없습니다. 배포 예정·마감·종료 과제는 이 그래프에서 제외됩니다.');
      const actions=el('div',null,{className:'dashboard-inline-actions'});
      actions.append(button('과제·채점 화면 열기',()=>render('assignments'),true));
      assignmentBody.append(actions);return;
    }
    if(reportErrors.length){
      const warning=el('p',`일부 과제의 제출 현황을 불러오지 못했습니다 (${reportErrors.length}개). 해당 과제는 아래에서 오류로 표시됩니다.`,{className:'dashboard-warning'});
      warning.setAttribute('role','status');assignmentBody.append(warning);
    }
    const legend=el('div',null,{className:'dashboard-chart-legend'});
    legend.setAttribute('aria-label','과제 진행 그래프 범례');
    [['submitted','제출 완료'],['missing','미제출'],['pending','채점 대기 (제출 답안 중)']].forEach(([kind,label])=>{
      const item=el('span',null,{className:'dashboard-legend-item'});
      const swatch=el('span','',{className:'dashboard-legend-swatch dashboard-legend-'+kind});
      swatch.setAttribute('aria-hidden','true');item.append(swatch,el('span',label));legend.append(item);
    });
    const list=el('div',null,{className:'dashboard-chart-list'});
    activeAssignments.forEach(a=>{
      const report=reports.get(a.id),counts=report?reportCounts(report):null;
      const className=a.class_name||classList.find(c=>c.id===a.class_id)?.name||'학급';
      const baseTitle=a.title||'제목 없는 과제';
      const titleText=a.bundle?`${a.bundle.title||baseTitle} · ${Number(a.bundle.position)+1}번 문항`:baseTitle;
      const row=button('',()=>openDashboardReport(a),true);
      row.className='dashboard-chart-row';row.dataset.assignmentId=a.id;
      const head=el('span',null,{className:'dashboard-chart-head'});
      head.append(el('span',titleText,{className:'dashboard-chart-title'}),el('span',className+' · '+assignmentStatus(a.state)+' · 마감 '+stamp(a.due_at),{className:'dashboard-chart-meta'}));
      row.append(head);
      if(!counts){
        row.setAttribute('aria-label',`${titleText}, ${className}, 제출 현황을 불러오지 못했습니다. 과제 상세 열기`);
        row.append(el('span','제출 현황을 불러오지 못했습니다.',{className:'dashboard-chart-error'}));
      }else{
        const aria=`${titleText}, ${className}, 제출 완료 ${counts.submitted}명, 미제출 ${counts.missing}명, 제출 대상 ${counts.total}명, 채점 대기 ${counts.pending}명. 과제 상세 열기`;
        row.setAttribute('aria-label',aria);
        addBarLine(row,'제출',[['submitted',counts.submitted],['missing',counts.missing]],counts.total,`제출 완료 ${counts.submitted}명, 미제출 ${counts.missing}명, 제출 대상 ${counts.total}명`);
        addBarLine(row,'채점',[['pending',counts.pending],['graded',Math.max(0,counts.submitted-counts.pending)]],counts.submitted,`채점 대기 ${counts.pending}명, 채점 완료·공개 ${Math.max(0,counts.submitted-counts.pending)}명, 제출 완료 ${counts.submitted}명 기준`);
        const axis=el('span',null,{className:'dashboard-bar-axis'});
        axis.append(el('span','0'),el('span','대상 '+formatNumber(counts.total)+'명'));
        row.append(axis);
        row.append(el('span',counts.total?`제출 ${counts.submitted} / 대상 ${counts.total} · 미제출 ${counts.missing} · 채점 대기 ${counts.pending}`:'제출 대상 0명',{className:'dashboard-chart-values'}));
      }
      list.append(row);
    });
    assignmentBody.append(legend,list,el('p',`막대를 누르면 해당 과제의 기존 제출 현황·채점 화면이 열립니다. 채점 막대의 분모는 제출 완료 답안 수입니다. 배포 예정 ${formatNumber(scheduledCount)}개, 마감·종료 ${formatNumber(closedCount)}개는 제외했습니다.`,{className:'dashboard-chart-hint'}));
  }
  function renderLearning(){
    learningBody.replaceChildren();
    if(!analyzeClasses.length){
      showEmpty(learningBody,'학습 분석 권한이 있는 학급이 없습니다. 공동 학급 권한은 학급·설정에서 확인할 수 있습니다.');
      const actions=el('div',null,{className:'dashboard-inline-actions'});
      actions.append(button('학급·설정 열기',()=>render('classes'),true));
      learningBody.append(actions);return;
    }
    const classesWithRecords=[],classesWithoutRecords=[];
    analyzeClasses.forEach(c=>{
      const result=statsByClass.get(c.id);
      if(!result){return;}
      if(result.error){return;}
      const groups=(Array.isArray(result.data?.groups)?result.data.groups:[]).filter(g=>Array.isArray(g.records)&&g.records.length);
      if(groups.length)classesWithRecords.push({room:c,groups});
      else classesWithoutRecords.push(c);
    });
    if(statsErrors.length){
      const warning=el('p',`일부 학급의 학습 결과를 불러오지 못했습니다 (${statsErrors.length}개). 해당 학급은 이 그래프에서 제외했습니다.`,{className:'dashboard-warning'});
      warning.setAttribute('role','status');learningBody.append(warning);
    }
    if(!classesWithRecords.length){
      if(classesWithoutRecords.length){
        showEmpty(learningBody,'분석 권한이 있는 학급에 아직 확정된 평가 기록이 없습니다. 확정·공개 전 채점은 학습 결과 그래프에 포함되지 않습니다.');
      }else if(!statsErrors.length){
        showEmpty(learningBody,'확정된 평가 기록이 없습니다.');
      }
      return;
    }
    const modeNames={score:'점수형',level:'수준형',feedback:'서술 피드백형'};
    classesWithRecords.forEach(({room,groups})=>{
      const classBox=el('div',null,{className:'dashboard-result-class'});
      const classHead=el('div',null,{className:'dashboard-result-class-head'});
      classHead.append(el('h3',room.name||'학급'),el('span',`${groups.length}개 평가 그룹`,{className:'dashboard-result-class-meta'}));
      classBox.append(classHead);
      groups.forEach(group=>{
        const mode=group.mode||'score';
        const sampledRecords=new Set((group.records||[]).map(r=>r.student_id)).size;
        const sample=Number(group.sample_students)||sampledRecords;
        const groupBox=el('article',null,{className:'dashboard-result-group'});
        const head=el('div',null,{className:'dashboard-result-head'});
        const titleBox=el('div',null,{className:'dashboard-result-title-box'});
        titleBox.append(el('h4',group.problem||'평가 결과',{className:'dashboard-result-title'}),el('p',`${modeNames[mode]||mode} · 학생별 최신 확정 평가 ${formatNumber(sample)}명`,{className:'dashboard-result-meta'}));
        head.append(titleBox);
        groupBox.append(head);
        if(mode==='score'){
          const maximum=Number(group.records[0]?.maximum)||(group.rubrics||[]).reduce((n,r)=>n+Number(r.max_score||0),0);
          const mean=group.mean===null||group.mean===undefined?null:Number(group.mean);
          if(mean!==null&&Number.isFinite(mean)&&maximum>0){
            groupBox.append(resultBar('총점 평균',`${mean.toFixed(2)} / ${maximum}`,mean/maximum,`총점 평균 ${mean.toFixed(2)}점, 만점 ${maximum}점`));
          }else{
            groupBox.append(el('p','확정된 점수형 집계가 없습니다.',{className:'dashboard-result-empty'}));
          }
          (group.rubrics||[]).forEach(rubric=>{
            const raw=group.criterion_means?.[rubric.id];
            const value=raw===null||raw===undefined?NaN:Number(raw);
            const max=Number(rubric.max_score)||0;
            if(Number.isFinite(value)&&max>0)groupBox.append(resultBar(rubric.label||'평가 기준',`${value.toFixed(2)} / ${max}`,value/max,`${rubric.label||'평가 기준'} 평균 ${value.toFixed(2)}점, 만점 ${max}점`));
          });
        }else if(mode==='level'){
          ['매우 잘함','잘함','보통','노력 필요'].forEach(level=>{
            const count=Number(group.levels?.[level])||0;
            groupBox.append(resultBar(level,`${formatNumber(count)}명`,sample?count/sample:0,`${level} ${count}명, 최신 확정 평가 ${sample}명 기준`));
          });
        }else{
          groupBox.append(el('p',`확정된 서술 피드백 ${formatNumber(sample)}명 · 점수 합산 없음`,{className:'dashboard-result-feedback'}));
        }
        const actions=el('div',null,{className:'dashboard-result-actions'});
        actions.append(button('학습 분석에서 보기',async()=>{setClassId(room.id);await render('statistics');},true));
        groupBox.append(actions);classBox.append(groupBox);
      });
      learningBody.append(classBox);
    });
    if(classesWithoutRecords.length)learningBody.append(el('p',`확정 평가 기록이 없는 분석 권한 학급 ${formatNumber(classesWithoutRecords.length)}개는 제외했습니다.`,{className:'dashboard-result-note'}));
    const excludedAnalyze=classList.length-analyzeClasses.length;
    if(excludedAnalyze>0)learningBody.append(el('p',`분석 권한이 없는 학급 ${formatNumber(excludedAnalyze)}개는 학습 결과에서 제외했습니다.`,{className:'dashboard-result-note'}));
    learningBody.append(el('p','그룹별 점수·수준·피드백을 서로 합산하지 않습니다. 세부 기간과 학생별 기록은 학습 분석 화면에서 확인하세요.',{className:'dashboard-chart-hint'}));
  }
  function renderReadiness(){
    if(!setup||typeof setup!=='object'||!setup.document||typeof setup.document!=='object'){
      showDashboardError(readinessBody,'운영 설정 상태를 불러오지 못했습니다. 설정 화면에서 현재 저장 상태를 확인해 주세요.');
      const actions=el('div',null,{className:'dashboard-inline-actions'});
      actions.append(button('설정 열기',()=>render('setup'),true));readinessBody.append(actions);return;
    }
    const doc=setup.document||{},policy=setup.policy||{};
    const testLabels={not_tested:'아직 안 함',passed:'확인함',needs_attention:'다시 확인 필요'};
    const device=doc.device_test||{},network=doc.network||{};
    const items=[];
    items.push(['개인 설정',setup.completed?'저장함':'설정 중',setup.completed?'내 계정에 저장되어 있습니다.':'설정 화면에서 내용을 채우고 저장해 주세요.',setup.completed?'ok':'neutral']);
    items.push(['실물 기기 확인',testLabels[device.status]||'아직 안 함',device.status==='passed'&&device.date?`확인함 · ${device.date}`:'학생이 쓰는 기기에서 한 번 열어 보고 "확인함"으로 저장해 주세요.',device.status==='passed'?'ok':device.status==='needs_attention'?'warn':'neutral']);
    items.push(['학교망 확인',testLabels[network.status]||'아직 안 함',network.status==='passed'?`확인함${network.date?' · '+network.date:''}`:'학교 와이파이에서 한 번 열어 보고 "확인함"으로 저장해 주세요.',network.status==='passed'?'ok':network.status==='needs_attention'?'warn':'neutral']);
    items.push(['개인정보 정책',policy.approved?'확인함':'아직 안 함',policy.approved?'정책을 확인했습니다.':'학생 기록을 얼마나 보관할지 정해 저장해 주세요.',policy.approved?'ok':'warn']);
    if(items.every(([,,,tone])=>tone==='ok')){
      readinessBody.replaceChildren(el('p','처음 설정을 모두 마쳤습니다.',{className:'readiness-summary'}));
      return;
    }
    const toneCounts={ok:0,warn:0,neutral:0};
    const grid=el('div',null,{className:'readiness-grid'});
    items.forEach(([label,value,detail,tone])=>{
      toneCounts[tone]=(toneCounts[tone]||0)+1;
      const item=el('div',null,{className:'readiness-item is-'+tone});
      const valueNode=el('span',value,{className:'readiness-value'});
      item.append(el('span',label,{className:'readiness-label'}),valueNode,el('span',detail,{className:'readiness-detail'}));
      grid.append(item);
    });
    const summary=el('p',`확인 완료 ${toneCounts.ok} / ${items.length} · 확인 전 ${toneCounts.neutral} · 주의 ${toneCounts.warn}`,{className:'readiness-summary'});
    const segments=el('div',null,{className:'readiness-segments'});
    segments.setAttribute('role','img');
    const segmentsLabel=`준비 항목 ${items.length}개 중 확인 완료 ${toneCounts.ok}개, 확인 전 ${toneCounts.neutral}개, 주의 ${toneCounts.warn}개`;
    segments.setAttribute('aria-label',segmentsLabel);
    segments.setAttribute('title',segmentsLabel);
    items.forEach(([label,value,,tone])=>{
      const segment=el('span','',{className:'readiness-segment is-'+tone});
      segment.setAttribute('title',label+' · '+value);
      segment.setAttribute('aria-label',label+' · '+value);
      segments.append(segment);
    });
    readinessBody.replaceChildren(summary,segments,grid);
    const actions=el('div',null,{className:'dashboard-inline-actions'});
    actions.append(button('설정 열기',()=>render('setup'),true));readinessBody.append(actions);
    readinessBody.append(el('p','표시된 내용은 선생님이 직접 확인해 저장한 기록입니다. 학교 승인은 학교 안내를 따라 주세요.',{className:'dashboard-chart-hint'}));
  }
  const actionLabels={grading:'채점 대기',missing:'미제출',general:'일반 과제 확인',peer:'동료 피드백 검토',help:'도움 요청'};
  const actionKeys=['grading','missing','general','peer','help'];
  const roomById=id=>classList.find(room=>room.id===id);
  const hasClassAction=(room,action)=>!!room&&(room.owner===true||(Array.isArray(room.permissions)&&room.permissions.includes(action)));
  const hasFullGrade=room=>!!room&&(room.owner===true||(hasClassAction(room,'grade')&&(!Array.isArray(room.subjects)||room.subjects.length===0)));
  const gradingAssignments=activeAssignments.filter(a=>hasFullGrade(roomById(a.class_id)));
  const gradeClasses=classList.filter(room=>hasClassAction(room,'grade'));
  const peerAssignments=activeAssignments.filter(a=>hasClassAction(roomById(a.class_id),'grade'));
  const helpClasses=classList.filter(room=>room.owner===true||hasClassAction(room,'read'));
  const helpStatusLabels={requested:'도움 요청',acknowledged:'확인함',resolved:'지원 완료'};
  const helpContextLabels={assignment:'과제',inquiry:'탐구 활동',game:'게임'};
  function timeValue(value){
    if(!value)return null;
    const parsed=Date.parse(value);
    return Number.isFinite(parsed)?parsed:null;
  }
  function waitLabel(value){
    const time=timeValue(value);
    if(time===null)return '';
    const hours=Math.max(0,Math.floor((Date.now()-time)/3600000));
    if(hours<1)return '1시간 미만 대기';
    if(hours<24)return hours+'시간 대기';
    return Math.floor(hours/24)+'일 대기';
  }
  // A01: the assignment deadline and the time a teacher has been waiting are
  // different clocks. Keep them as separate chips and separate sort keys so an
  // item can never look like it has been "waiting" since its due date.
  function actionDueMeta(item){
    const due=timeValue(item.dueAt);
    if(due===null)return {label:'마감일 미기록',kind:'none'};
    return due<Date.now()
      ?{label:'마감 지남 '+stamp(item.dueAt),kind:'overdue'}
      :{label:'마감 '+stamp(item.dueAt),kind:'due'};
  }
  function actionWaitMeta(item){
    const wait=timeValue(item.waitSince);
    if(wait===null)return null;
    return {label:'교사 처리 대기 '+waitLabel(item.waitSince),kind:'wait'};
  }
  function actionTiming(item){
    const due=actionDueMeta(item),wait=actionWaitMeta(item);
    return [due.label,wait?wait.label:null].filter(Boolean).join(' · ');
  }
  const actionSortLabels={
    priority:'우선순위(기한 지남 → 오래 대기 → 마감 임박)',
    due:'과제 마감일 순',
    wait:'교사 처리 대기 순',
    class:'학급·분류 순'
  };
  const actionSortNotes={
    priority:'기한이 지난 과제를 먼저, 그다음 교사가 오래 기다린 항목, 그다음 마감이 가까운 항목 순으로 보여 줍니다. 마감일과 대기 시간은 각각 다른 기준으로 계산합니다.',
    due:'과제 마감일이 빠른 항목부터 보여 줍니다. 마감일이 없는 항목은 뒤에 두며, 교사 처리 대기 시간은 정렬에 쓰지 않습니다.',
    wait:'교사가 처리하지 못한 채 기다린 시간이 긴 항목부터 보여 줍니다. 과제 마감일은 정렬에 쓰지 않습니다.',
    class:'학급 이름과 처리 분류 순으로 묶어 보여 줍니다. 마감일·대기 시간은 정렬에 쓰지 않습니다.'
  };
  function compareIds(a,b){return String(a.id||'').localeCompare(String(b.id||''));}
  function actionSort(a,b){
    const now=Date.now();
    const dueA=timeValue(a.dueAt),dueB=timeValue(b.dueAt),waitA=timeValue(a.waitSince),waitB=timeValue(b.waitSince);
    if(actionSortMode==='class'){
      return String(a.className||'').localeCompare(String(b.className||''))
        ||String(a.category||'').localeCompare(String(b.category||''))
        ||String(a.title||'').localeCompare(String(b.title||''))
        ||compareIds(a,b);
    }
    if(actionSortMode==='due'){
      if(dueA===null&&dueB===null)return compareIds(a,b);
      if(dueA===null)return 1;
      if(dueB===null)return -1;
      return dueA-dueB||compareIds(a,b);
    }
    if(actionSortMode==='wait'){
      if(waitA===null&&waitB===null)return compareIds(a,b);
      if(waitA===null)return 1;
      if(waitB===null)return -1;
      return waitA-waitB||compareIds(a,b);
    }
    if(a.category==='help'&&b.category==='help'&&!a.active&&!b.active){
      const solvedA=timeValue(a.resolvedAt||a.updatedAt),solvedB=timeValue(b.resolvedAt||b.updatedAt);
      if(solvedA!==null&&solvedB!==null&&solvedA!==solvedB)return solvedB-solvedA;
    }
    // priority: overdue deadline first, then longest teacher wait, then the
    // nearest upcoming deadline, then items with neither clock.
    const rank=item=>{
      if(item.due!==null&&item.due<now)return 0;
      if(item.wait!==null)return 1;
      if(item.due!==null)return 2;
      return 3;
    };
    const ra=rank({due:dueA,wait:waitA}),rb=rank({due:dueB,wait:waitB});
    if(ra!==rb)return ra-rb;
    if(ra===0||ra===2)return (dueA??Infinity)-(dueB??Infinity)||compareIds(a,b);
    if(ra===1)return (waitA??Infinity)-(waitB??Infinity)||compareIds(a,b);
    return compareIds(a,b);
  }
  function actionErrorsFor(key){
    if(key==='grading')return reportErrors.filter(a=>gradingAssignments.some(x=>x.id===a.id));
    if(key==='missing')return reportErrors;
    return actionErrors[key]||[];
  }
  function actionAvailable(key){
    if(!classList.length)return false;
    if(key==='grading')return classList.some(room=>hasFullGrade(room));
    if(key==='general'||key==='peer')return gradeClasses.length>0;
    if(key==='help')return helpClasses.length>0;
    return true;
  }
  function actionState(key){
    const available=actionAvailable(key),errors=actionErrorsFor(key);
    const rows=actionItems.filter(item=>item.category===key);
    const count=rows.reduce((sum,item)=>sum+item.count,0);
    if(!available)return {available:false,rows,count:null,errors};
    if(errors.length&&!rows.length)return {available:true,rows,count:null,errors};
    return {available:true,rows,count,errors,partial:errors.length>0};
  }
  function setActionFilter(key){
    actionFilter=key;actionExpanded=false;renderActionCenter();
  }
  function setActionSort(key){
    actionSortMode=Object.prototype.hasOwnProperty.call(actionSortLabels,key)?key:'priority';
    actionExpanded=false;renderActionCenter();
  }
  function openActionItem(item){
    setClassId(item.classId);
    if(item.category==='general'){
      if(typeof openTaskRecordsModal==='function')return openTaskRecordsModal(parent,item.taskId);
      return openAssignmentTab('general');
    }
    if(item.assignmentId){
      const preset=item.category==='grading'?'pending':item.category==='missing'?'missing':'';
      return openReport(parent,item.assignmentId,preset);
    }
    return render('assignments');
  }
  function helpStatusMeta(item){
    if(item.status==='acknowledged')return '확인 '+stamp(item.acknowledgedAt)+(item.acknowledgedBy?' · '+item.acknowledgedBy:'');
    if(item.status==='resolved')return '지원 완료 '+stamp(item.resolvedAt)+(item.resolvedBy?' · '+item.resolvedBy:'');
    return '요청 '+stamp(item.requestedAt);
  }
  function applyHelpData(classIdValue,data){
    const cid=data?.class_id||classIdValue;
    for(let index=actionItems.length-1;index>=0;index--){
      if(actionItems[index].category==='help'&&actionItems[index].classId===cid)actionItems.splice(index,1);
    }
    (Array.isArray(data?.items)?data.items:[]).forEach(request=>{
      if(!request||!request.id)return;
      actionItems.push({
        id:'help:'+request.id,
        category:'help',
        classId:request.class_id||cid,
        className:data.class_name||roomById(cid)?.name||'학급',
        requestId:request.id,
        contextType:request.context_type||'',
        contextId:request.context_id||'',
        title:request.context_title||'활동',
        studentName:request.student_name||'학생',
        studentId:request.student_id||'',
        status:request.status||'requested',
        statusLabel:request.status_label||helpStatusLabels[request.status]||'도움 요청',
        active:request.active===true,
        requestedAt:request.requested_at||null,
        updatedAt:request.updated_at||null,
        acknowledgedAt:request.acknowledged_at||null,
        acknowledgedBy:request.acknowledged_by||'',
        resolvedAt:request.resolved_at||null,
        resolvedBy:request.resolved_by||'',
        count:request.active===true||['requested','acknowledged'].includes(request.status)?1:0,
        dueAt:null,
        waitSince:request.active===true?(request.requested_at||null):null
      });
    });
    actionErrors.help=actionErrors.help.filter(room=>room.id!==cid);
  }
  async function loadHelpClass(classIdValue){
    try{
      const data=await api('help-requests?class_id='+encodeURIComponent(classIdValue));
      applyHelpData(classIdValue,data);
    }catch(error){
      actionErrors.help=actionErrors.help.filter(room=>room.id!==classIdValue);
      const room=roomById(classIdValue);
      if(room)actionErrors.help.push(room);
      notice(error.message||'도움 요청 목록을 다시 불러오지 못했습니다.',true);
    }
    renderActionCenter();
    if(restLoaded)renderStudents();
  }
  async function changeHelpStatus(item,status,trigger){
    const row=trigger.closest?.('.teacher-help-row');
    const buttons=row?Array.from(row.querySelectorAll('button')):[trigger];
    buttons.forEach(btn=>{btn.disabled=true;});
    const original=trigger.textContent;
    trigger.textContent='저장 중…';
    try{
      await api('help-request-status',{class_id:item.classId,request_id:item.requestId,status});
      notice(status==='acknowledged'?'도움 요청을 확인으로 표시했습니다.':'도움 요청을 지원 완료로 표시했습니다.');
      await loadHelpClass(item.classId);
    }catch(error){
      buttons.forEach(btn=>{btn.disabled=false;});
      trigger.textContent=original;
      notice(error.message||'도움 요청 상태를 저장하지 못했습니다.',true);
    }
  }
  function actionRow(item){
    if(item.category==='help')return helpRequestRow(item);
    const row=button('',()=>openActionItem(item),true);
    row.className='teacher-action-row';
    row.dataset.actionCategory=item.category;
    row.dataset.actionId=item.id;
    row.setAttribute('aria-label',`${actionLabels[item.category]} · ${item.className} · ${item.title} · ${formatNumber(item.count)}건 · ${actionTiming(item)} · 기존 처리 화면 열기`);
    const head=el('span',null,{className:'teacher-action-row-head'});
    const category=el('span',actionLabels[item.category],{className:'teacher-action-category'});
    const count=el('span',formatNumber(item.count)+'건',{className:'teacher-action-count'});
    head.append(category,count);
    if(Number.isFinite(item.total)&&item.total>0){
      const ratio=Math.max(0,Math.min(1,item.count/item.total));
      const ratioLabel=item.category==='missing'
        ?`대상 ${formatNumber(item.total)}명 중 ${formatNumber(item.count)}명`
        :`제출 답안 ${formatNumber(item.total)}건 중 ${formatNumber(item.count)}건`;
      const meter=el('span',null,{className:'teacher-action-meter is-'+(item.category==='missing'?'missing':'grading')});
      meter.setAttribute('role','img');
      meter.setAttribute('aria-label',ratioLabel);
      meter.setAttribute('title',ratioLabel);
      const fill=el('span','',{className:'teacher-action-meter-fill'});
      fill.style.width=ratio>0?`max(3px, ${ratio*100}%)`:'0%';
      fill.setAttribute('aria-hidden','true');
      meter.append(fill);
      head.append(meter,el('span',ratioLabel,{className:'teacher-action-ratio'}));
    }
    const title=el('span',item.title||'이름 없는 항목',{className:'teacher-action-title'});
    const meta=el('span',null,{className:'teacher-action-meta'});
    meta.append(el('span',item.className||'학급',{className:'teacher-action-class'}));
    const due=actionDueMeta(item),wait=actionWaitMeta(item);
    meta.append(el('span',due.label,{className:'teacher-action-clock teacher-action-due is-'+due.kind}));
    if(wait)meta.append(el('span',wait.label,{className:'teacher-action-clock teacher-action-wait'}));
    row.append(head,title,meta,el('span','기존 화면 열기',{className:'teacher-action-cta'}));
    return row;
  }
  function helpRequestRow(item){
    const row=el('div',null,{className:'teacher-action-row teacher-help-row'});
    row.dataset.actionCategory=item.category;
    row.dataset.actionId=item.id;
    const head=el('div',null,{className:'teacher-action-row-head'});
    const category=el('span',actionLabels[item.category],{className:'teacher-action-category'});
    const status=el('span',helpStatusLabels[item.status]||'도움 요청',{className:'teacher-help-status is-'+(item.status||'requested')});
    head.append(category,status);
    const title=el('span',`${item.studentName||'학생'} · ${item.title||'활동'}`,{className:'teacher-action-title'});
    const meta=el('span',null,{className:'teacher-action-meta'});
    meta.append(el('span',`${item.className||'학급'} · ${helpContextLabels[item.contextType]||'활동'} · ${helpStatusMeta(item)}`,{className:'teacher-action-class'}));
    const wait=actionWaitMeta(item);
    if(wait)meta.append(el('span',wait.label,{className:'teacher-action-clock teacher-action-wait'}));
    row.append(head,title,meta);
    const actions=el('div',null,{className:'teacher-help-actions'});
    if(item.status==='requested'){
      const confirmButton=button('확인',()=>changeHelpStatus(item,'acknowledged',confirmButton),true);
      confirmButton.className='teacher-help-action';
      confirmButton.setAttribute('aria-label',`${item.studentName||'학생'} 학생의 ${item.title||'활동'} 도움 요청 확인`);
      actions.append(confirmButton);
    }else if(item.status==='acknowledged'){
      const resolveButton=button('지원 완료',()=>changeHelpStatus(item,'resolved',resolveButton),true);
      resolveButton.className='teacher-help-action is-primary';
      resolveButton.setAttribute('aria-label',`${item.studentName||'학생'} 학생의 ${item.title||'활동'} 도움 요청 지원 완료`);
      actions.append(resolveButton);
    }else{
      actions.append(el('span','처리 완료',{className:'teacher-help-done'}));
    }
    if(item.contextType==='assignment'&&item.contextId){
      const openButton=button('과제 화면',()=>openReport(parent,item.contextId),true);
      openButton.className='secondary teacher-help-open';
      actions.append(openButton);
    }
    row.append(actions);
    return row;
  }
  function renderActionCenter(){
    actionBody.replaceChildren();
    if(!actionFilter||!actionKeys.includes(actionFilter))actionFilter='all';
    const states=Object.fromEntries(actionKeys.map(key=>[key,actionState(key)]));
    const availableKeys=actionKeys.filter(key=>states[key].available&&states[key].count!==null);
    const allCount=availableKeys.reduce((sum,key)=>sum+states[key].count,0);
    const filters=el('div',null,{className:'teacher-action-filters'});
    filters.setAttribute('role','group');filters.setAttribute('aria-label','처리 목록 분류');
    const makeFilter=(key,label,count,available,error)=>{
      const active=actionFilter===key;
      const btn=button('',()=>setActionFilter(key),true);
      btn.className='teacher-action-filter'+(active?' is-active':'')+(count===0?' is-zero':'');
      btn.setAttribute('aria-pressed',active?'true':'false');
      btn.append(el('span',label,{className:'teacher-action-filter-label'}),el('span',error?'확인 실패':available?(count===null?'—':formatNumber(count)):'권한 없음',{className:'teacher-action-filter-count'}));
      btn.setAttribute('aria-label',`${label}, ${error?'확인 실패':available?count===null?'확인 불가':formatNumber(count):'권한 없음'}`);
      if(!available)btn.disabled=true;
      filters.append(btn);
    };
    makeFilter('all','전체',allCount,true,false);
    actionKeys.forEach(key=>{
      const state=states[key];
      makeFilter(key,actionLabels[key],state.count,state.available,state.errors.length>0&&state.count===null);
    });
    if(!Object.prototype.hasOwnProperty.call(actionSortLabels,actionSortMode))actionSortMode='priority';
    const sortBar=el('div',null,{className:'teacher-action-sortbar'});
    const sortLabel=el('label',null,{className:'teacher-action-sort-label'});
    sortLabel.append(el('span','정렬 기준'));
    const sortSelect=el('select',null,{className:'teacher-action-sort','ariaLabel':'처리 목록 정렬 기준'});
    Object.entries(actionSortLabels).forEach(([value,label])=>option(sortSelect,value,label));
    sortSelect.value=actionSortMode;
    sortSelect.onchange=()=>setActionSort(sortSelect.value);
    sortLabel.append(sortSelect);
    sortBar.append(sortLabel,el('p',actionSortNotes[actionSortMode],{className:'teacher-action-sort-note'}));
    const rows=actionFilter==='all'?actionItems.slice():actionItems.filter(item=>item.category===actionFilter);
    rows.sort(actionSort);
    const visible=actionExpanded?rows:rows.slice(0,6);
    const list=el('div',null,{className:'teacher-action-list'});
    visible.forEach(item=>list.append(actionRow(item)));
    const notices=el('div',null,{className:'teacher-action-notices'});
    notices.setAttribute('role','status');
    const selectedKeys=actionFilter==='all'?actionKeys:[actionFilter];
    selectedKeys.forEach(key=>{
      const state=states[key];
      if(!state.available)notices.append(el('p',`${actionLabels[key]}: 이 작업을 처리할 권한이 있는 학급이 없습니다.`,{className:'dashboard-warning'}));
      else if(state.errors.length&&state.count===null)notices.append(el('p',`${actionLabels[key]}: 항목을 불러오지 못했습니다. 잠시 후 다시 확인해 주세요.`,{className:'dashboard-warning'}));
      else if(state.partial)notices.append(el('p',`${actionLabels[key]}: 일부 항목을 불러오지 못해 확인된 항목만 표시합니다.`,{className:'dashboard-warning'}));
    });
    const anyUnavailable=actionKeys.some(key=>!states[key].available);
    const anyErrors=actionKeys.some(key=>states[key].errors.length>0);
    const anyAvailable=actionKeys.some(key=>states[key].available);
    if(actionFilter!=='all'&&!rows.length&&!notices.querySelector?.('p'))notices.append(el('p','선택한 분류에 현재 처리할 항목이 없습니다.',{className:'dashboard-empty'}));
    if(!actionItems.length&&actionFilter==='all'&&!anyUnavailable&&!anyErrors){
      notices.replaceChildren(el('p','지금 처리할 일이 없습니다.',{className:'dashboard-empty'}));
    }
    if(!actionItems.length&&!anyAvailable){
      notices.replaceChildren(el('p','처리 목록을 확인할 수 있는 학급 권한이 없습니다.',{className:'dashboard-empty'}));
    }
    actionBody.append(filters,sortBar,notices,list);
    if(rows.length>6){
      const more=button(actionExpanded?'접기':'더 보기 ('+formatNumber(rows.length-6)+'개)',()=>{actionExpanded=!actionExpanded;renderActionCenter();},true);
      more.className='teacher-action-more';
      actionBody.append(more);
    }
    if(Object.values(states).some(state=>state.errors.length)||!Object.values(states).some(state=>state.available)){
      const retry=button('다시 확인',()=>render('dashboard'),true);
      retry.className='teacher-action-retry';
      actionBody.append(retry);
    }
  }
  const studentSortSelect=el('select',null,{className:'dashboard-student-sort'});
  studentSortSelect.setAttribute('aria-label','학생 정렬');
  [['number','번호순'],['attention','먼저 살펴볼 학생']].forEach(([value,text])=>studentSortSelect.append(el('option',text,{value})));
  studentSortSelect.onchange=()=>{studentSortMode=studentSortSelect.value;renderStudents();};
  let studentFetch=null;
  function renderStudents(){
    if(!classId){showEmpty(studentBody,'위쪽에서 학급을 고르면 학생별 현황이 보입니다.');return;}
    const roster=studentsByClass.get(classId);
    if(!roster){
      if(studentFetch!==classId){
        studentFetch=classId;
        const requested=classId;
        showLoading(studentBody);
        api('students?class_id='+encodeURIComponent(requested)).then(list=>{
          if(stopped)return;
          studentsByClass.set(requested,Array.isArray(list)?list:[]);
          studentFetch=null;renderStudents();
        }).catch(error=>{studentFetch=null;if(!stopped&&requested===classId)showDashboardError(studentBody,error.message||'학생 명단을 불러오지 못했습니다.');});
      }
      return;
    }
    const classAssignments=activeAssignments.filter(a=>a.class_id===classId);
    const helps=actionItems.filter(item=>item.category==='help'&&item.classId===classId);
    const rows=studentStatusRows(roster,classAssignments,reports,helps,studentSortMode);
    if(!rows.length){showEmpty(studentBody,'이 학급에 등록된 학생이 없습니다.');return;}
    const list=el('div',null,{className:'dashboard-student-list'});
    list.setAttribute('role','list');
    rows.forEach(row=>{
      const line=el('div',null,{className:'dashboard-student-row'});
      line.setAttribute('role','listitem');
      const submit=el('div',null,{className:'dashboard-student-submit'});
      if(row.total===0)submit.append(el('span','진행 중 과제 없음',{className:'muted dashboard-student-none'}));
      else{
        const text=`제출 ${row.submitted} / ${row.total}`;
        submit.append(el('span',text,{className:'dashboard-student-count'}),tgBarSvg([{value:row.submitted,kind:'done'},{value:row.missing,kind:'miss'}],{label:`${row.name} ${text}`}));
      }
      if(row.unknown>0)submit.append(el('small','일부 과제 확인 중',{className:'muted dashboard-student-pending'}));
      const help=el('div',null,{className:'dashboard-student-help'});
      if(row.help>0){
        const badge=button('도움 요청 '+row.help,()=>{actionCard.scrollIntoView?.({behavior:'smooth',block:'start'});},true);
        badge.className='secondary dashboard-student-help-badge';
        badge.setAttribute('aria-label',`${row.name} 도움 요청 ${row.help}건, 처리 대기열로 이동`);
        help.append(badge);
      }else help.append(el('span','없음',{className:'muted'}));
      line.append(el('span',String(row.number??''),{className:'dashboard-student-number'}),el('strong',row.name,{className:'dashboard-student-name'}),submit,help);
      list.append(line);
    });
    const bar=el('div',null,{className:'dashboard-student-toolbar'});
    const sortLabel=el('label','정렬 ',{className:'dashboard-student-sort-label'});
    sortLabel.append(studentSortSelect);
    bar.append(sortLabel);
    studentBody.replaceChildren(bar,list);
  }
  function renderFeatures(){
    const aggregate=aggregateReports();
    const reportPartial=reportErrors.length>0;
    const featureGrid=el('div',null,{className:'dashboard-feature-grid'});
    const addFeature=(iconKey,title,description,metric,note,actionLabel,action)=>{
      const box=el('article',null,{className:'dashboard-feature'});
      const icon=el('span','',{className:'dashboard-feature-icon is-'+iconKey});
      icon.setAttribute('aria-hidden','true');
      box.append(icon,el('h3',title),el('p',description,{className:'dashboard-feature-description'}),el('p',metric,{className:'dashboard-feature-metric'+(iconKey==='activity'?' is-muted':'')}),...(note?[el('p',note,{className:'dashboard-feature-note'})]:[]));
      const actions=el('div',null,{className:'dashboard-feature-actions'});
      actions.append(button(actionLabel,action,true));box.append(actions);featureGrid.append(box);
    };
    addFeature('lesson','수업하기','과제 배포·제출·채점으로 이어지는 영역',`${formatNumber(activeAssignments.length)}개 진행 중${aggregate.loaded?` · ${formatNumber(aggregate.pending)}건 채점 대기`:''}`,reportPartial?'일부 과제 제출 현황 확인 불가':'현재 제출 가능한 과제 기준','과제·채점 열기',()=>render('assignments'));
    addFeature('materials','자료 준비','문제은행·교육과정·수업 템플릿 영역',problemCount===null?'자료 수 확인 불가':`${formatNumber(problemCount)}개 문제은행 자료`,'내 문제은행의 보관 제외 자료 수 · 사용량 아님','문제은행 열기',()=>render('problems'));
    addFeature('activity','활동·기록','탐구·게임·투표·학습 분석 영역','사용량 집계 데이터 없음','','학습 분석 열기',()=>render('statistics'));
    addFeature('classes','학급·설정','학급·학생·공동 운영·개인정보 설정 영역',`${formatNumber(classList.length)}개 학급 접근`,'공동 학급 포함 · 활성 학급 기준','학급 관리 열기',()=>render('classes'));
    featureBody.replaceChildren(featureGrid);
    featureBody.append(el('p','영역별 실제 자료 수와 현재 상태만 표시합니다. 메뉴가 있다는 사실이나 방문 횟수를 기능 사용량으로 간주하지 않습니다.',{className:'dashboard-chart-hint'}));
  }

  // Ask at most six at a time, in the order asked. What is still waiting when the teacher leaves this view is not sent.
  const waitingCalls=[];let callsOut=0;
  const sendWaiting=()=>{
    if(stopped){waitingCalls.splice(0).forEach(job=>job.reject(new Error('stopped')));return;}
    while(callsOut<6&&waitingCalls.length){
      const job=waitingCalls.shift();callsOut++;
      api(job.path).then(job.resolve,job.reject).finally(()=>{callsOut--;sendWaiting();});
    }
  };
  const ask=path=>new Promise((resolve,reject)=>{waitingCalls.push({path,resolve,reject});sendWaiting();});
  // Set once the student and learning-result data has been drawn; until then a help-request change does not redraw the student card.
  let restLoaded=false;

  try{
    // The to-do card leads the screen: its four kinds of request are asked first and it is drawn as soon as they answered.
    const reportLoad=Promise.allSettled(activeAssignments.map(a=>ask('submissions?assignment_id='+encodeURIComponent(a.id))));
    const helpLoad=Promise.allSettled(helpClasses.map(c=>ask('help-requests?class_id='+encodeURIComponent(c.id))));
    const taskLoad=Promise.allSettled(gradeClasses.map(c=>ask('general-tasks?class_id='+encodeURIComponent(c.id))));
    const peerLoad=Promise.allSettled(peerAssignments.map(a=>ask('peer-reviews-teacher?assignment_id='+encodeURIComponent(a.id)+'&status=pending_review')));
    const studentLoad=Promise.allSettled(classList.map(c=>ask('students?class_id='+encodeURIComponent(c.id))));
    const statsLoad=Promise.allSettled(analyzeClasses.map(c=>ask('statistics?class_id='+encodeURIComponent(c.id))));
    const [reportResults,taskResults,peerResults,helpResults]=await Promise.all([reportLoad,taskLoad,peerLoad,helpLoad]);
    if(stopped)return;
    reportResults.forEach((result,index)=>{
      const a=activeAssignments[index];
      if(result.status==='fulfilled'&&result.value&&Array.isArray(result.value.students))reports.set(a.id,result.value);
      else reportErrors.push(a);
    });
    taskResults.forEach((result,index)=>{
      const room=gradeClasses[index];
      if(result.status!=='fulfilled'||!Array.isArray(result.value)){
        actionErrors.general.push(room);
        return;
      }
      result.value.forEach(task=>{
        if(task.status!=='published')return;
        const count=Number(task.stats?.completed)||0;
        if(count<1)return;
        actionItems.push({
          id:'general:'+task.id,
          category:'general',
          classId:room.id,
          className:room.name||'학급',
          taskId:task.id,
          title:task.title||'일반 과제',
          count,
          dueAt:task.due_at||null,
          waitSince:null
        });
      });
    });
    peerResults.forEach((result,index)=>{
      const assignment=peerAssignments[index];
      if(result.status!=='fulfilled'||!Array.isArray(result.value)){
        actionErrors.peer.push(assignment);
        return;
      }
      const reviews=result.value.filter(review=>review.status==='pending_review');
      const count=reviews.length;
      if(!count)return;
      const oldest=reviews.reduce((value,review)=>{
        const time=timeValue(review.created_at);
        return time!==null&&(value===null||time<value)?time:value;
      },null);
      actionItems.push({
        id:'peer:'+assignment.id,
        category:'peer',
        classId:assignment.class_id,
        className:assignment.class_name||roomById(assignment.class_id)?.name||'학급',
        assignmentId:assignment.id,
        title:assignment.title||'과제',
        count,
        dueAt:assignment.due_at||null,
        waitSince:oldest!==null?new Date(oldest).toISOString():null
      });
    });
    helpClasses.forEach((room,index)=>{
      const result=helpResults[index];
      if(!result||result.status!=='fulfilled'||!result.value||!Array.isArray(result.value.items)){
        actionErrors.help.push(room);
        return;
      }
      applyHelpData(room.id,result.value);
    });
    activeAssignments.forEach(assignment=>{
      const report=reports.get(assignment.id);
      if(!report)return;
      const room=roomById(assignment.class_id);
      const counts=reportCounts(report);
      const pendingStudents=Array.isArray(report.students)?report.students.filter(s=>submittedStatus(s)&&!['graded','published'].includes(s.grading_status)):[];
      if(counts.pending&&hasFullGrade(room)){
        const oldest=pendingStudents.reduce((value,student)=>{
          const time=timeValue(student.submitted_at);
          return time!==null&&(value===null||time<value)?time:value;
        },null);
        actionItems.push({
          id:'grading:'+assignment.id,
          category:'grading',
          classId:assignment.class_id,
          className:assignment.class_name||room?.name||'학급',
          assignmentId:assignment.id,
          title:assignment.title||'과제',
          count:counts.pending,
          total:counts.submitted,
          dueAt:assignment.due_at||null,
          waitSince:oldest!==null?new Date(oldest).toISOString():null
        });
      }
      if(counts.missing){
        actionItems.push({
          id:'missing:'+assignment.id,
          category:'missing',
          classId:assignment.class_id,
          className:assignment.class_name||room?.name||'학급',
          assignmentId:assignment.id,
          title:assignment.title||'과제',
          count:counts.missing,
          total:counts.total,
          dueAt:assignment.due_at||null,
          waitSince:null
        });
      }
    });
    renderActionCenter();renderAssignments();
    const [studentResults,statsResults]=await Promise.all([studentLoad,statsLoad]);
    if(stopped)return;
    const studentSet=new Set();
    studentResults.forEach((result,index)=>{
      const room=classList[index];
      if(result.status==='fulfilled'&&Array.isArray(result.value)){
        if(room?.id)studentsByClass.set(room.id,result.value);
        memberships+=result.value.length;
        result.value.forEach(s=>{if(s&&s.id)studentSet.add(s.id);});
      }else studentErrors.push(room?.id||index);
    });
    uniqueStudents=studentSet.size;
    if(classList.length===0)studentErrors=[];
    statsResults.forEach((result,index)=>{
      const room=analyzeClasses[index];
      if(result.status==='fulfilled'&&result.value&&Array.isArray(result.value.groups))statsByClass.set(room.id,{data:result.value});
      else statsErrors.push(room);
    });
    aggregateReports();
    const warningParts=[];
    if(studentErrors.length)warningParts.push(`학생 수 ${studentErrors.length}개 학급 확인 불가`);
    if(reportErrors.length)warningParts.push(`제출 현황 ${reportErrors.length}개 과제 확인 불가`);
    if(statsErrors.length)warningParts.push(`학습 결과 ${statsErrors.length}개 학급 확인 불가`);
    if(actionErrors.help.length)warningParts.push(`도움 요청 ${actionErrors.help.length}개 학급 확인 불가`);
    if(classList.length){
      scope.textContent=`데이터 범위: 접근 가능한 활성 학급 전체 ${formatNumber(classList.length)}개 · 고유 학생 ${studentErrors.length&&uniqueStudents===0?'확인 불가':formatNumber(uniqueStudents)}명 · 진행 중 과제 ${formatNumber(activeAssignments.length)}개`;
      scopeNote.textContent='상단의 학급 선택은 상세 화면 이동에 사용됩니다. 이 요약은 공동 학급을 포함해 내가 접근할 수 있는 학급 전체를 집계합니다.';
    }else{
      scope.textContent='데이터 범위: 접근 가능한 활성 학급이 없습니다.';
      scopeNote.textContent='학급을 만들고 학생을 등록하면 프로그램 현황이 표시됩니다. 상단의 학급 선택은 상세 화면 이동에 사용됩니다.';
    }
    if(warningParts.length)scopeNote.textContent+=' '+warningParts.join(' · ')+'.';
    restLoaded=true;
    renderSummary();renderLearning();renderReadiness();renderStudents();renderFeatures();
    if(hero){const aggregate=aggregateReports();hero.update({loaded:aggregate.loaded>0||activeAssignments.length===0,pending:aggregate.pending,missing:aggregate.missing,students:uniqueStudents});}
  }catch(error){
    if(stopped)return;
    scope.textContent='데이터 범위를 확인하지 못했습니다.';
    scopeNote.textContent='대시보드 데이터를 불러오는 중 오류가 발생했습니다. 현황 새로고침을 눌러 다시 시도해 주세요.';
    [summaryBody,actionBody,assignmentBody,learningBody,readinessBody,studentBody,featureBody].forEach(host=>showDashboardError(host,error.message||'현황을 불러오지 못했습니다.'));
  }
}
async function classView(parent) {
  // 한 번 쓰고 지우는 요청: 공동 교사 구역이나 처리 기록 카드를 처음부터 펼쳐 보여 준다.
  const manageRequest=classManageRequest;classManageRequest=null;
  // Archived classes: one row per class with a restore button. A failed list shows only its own error line.
  const archivedList=async box=>{
    let rows;
    try{rows=await api('archived-classes');}
    catch(error){box.append(el('p',error.message||'보관된 학급을 불러오지 못했습니다.',{className:'error'}));return 0;}
    if(!Array.isArray(rows))rows=[];
    rows.forEach(c=>{
      const row=el('div',null,{className:'archived-class-row'});
      row.append(el('strong',c.name),button('복원',async()=>{
        await api('class-archive',{class_id:c.id,restore:true});
        await refresh();setClassId(c.id);await render('classes');notice('「'+c.name+'」 학급을 복원했습니다.');
      },true));
      box.append(row);
    });
    return rows.length;
  };
  const classManageCard=room=>{
    const details=foldCard(parent,'학급 관리',manageRequest==='coteachers'),info=el('div',null,{className:'class-manage-section'});
    info.append(el('h3','학급 정보'));
    const name=field(info,'학급명','manageName',room.name),grade=field(info,'학년','manageGrade','','select'),section=field(info,'반','manageSection',room.section||'');
    option(grade,'','선택 안 함');GRADE_OPTIONS.forEach(([v,label])=>option(grade,v,label));
    const current=room.grade||'';
    if(current&&!GRADE_OPTIONS.some(([v])=>v===current))option(grade,current,current+' (지금 값)');
    grade.value=current;
    if(isCloudMode()&&room.academic_revision)info.append(el('p',"학년을 바꾸면 위 '학교급·학년·학기'의 학년도 같이 바뀝니다.",{className:'utility-help'}));
    info.append(button('학급 정보 저장',async()=>{
      await api('class-update',{class_id:room.id,name:name.value,grade:grade.value,section:section.value});
      await refresh();await render('classes');notice('학급 정보를 저장했습니다.');
    }));
    const coteachers=el('div',null,{className:'class-manage-section'});
    coteachers.append(el('h3','공동 교사'));
    empty(coteachers,isCloudMode()
      ?'내 학급에 다른 선생님을 초대합니다. 받은 선생님이 수락해야 권한이 생기며, 다른 학교 선생님도 초대할 수 있습니다. 학생 계정 관리와 학교 처리 기록은 대표 교사만 바꿉니다.'
      :'이 교사용 PC의 다른 교사 계정에 학급 권한을 줍니다. 학생 계정 관리와 학교 처리 기록은 대표 교사만 바꿉니다.');
    const coteacherLoad=lazyFold(details,()=>coteacherClassBody(coteachers,room));
    const keep=el('div',null,{className:'class-manage-section'});
    keep.append(el('h3','이 학급 보관'),el('p','보관하면 답안·기록은 그대로 남고, 학생 접속과 열린 수업이 멈춥니다. 보관된 학급은 아래에서 다시 복원할 수 있습니다.',{className:'utility-help'}));
    keep.append(button('이 학급 보관',async()=>{
      if(!await appConfirm('「'+room.name+'」 학급을 보관할까요? 답안은 삭제되지 않으며 학생 접속이 중단됩니다.',{okLabel:'보관하기'}))return;
      await api('class-archive',{class_id:room.id});
      setClassId('');await refresh();await render('classes');notice('학급을 보관했습니다.');
    },true));
    const archived=el('div',null,{className:'class-manage-section'});
    archived.append(el('h3','보관된 학급'));
    details.append(info,coteachers,keep,archived);
    const archivedLoad=archivedList(archived).then(count=>{if(!count&&!archived.querySelector('.error'))empty(archived,'보관된 학급이 없습니다.');});
    return Promise.all([archivedLoad,coteacherLoad]).then(()=>{if(manageRequest==='coteachers')coteachers.scrollIntoView?.({block:'start'});});
  };
  const archivedCard=async()=>{
    const box=card(parent,'보관된 학급');
    const count=await archivedList(box);
    if(!count&&!box.querySelector('.error'))box.remove();
  };
  const classForm=open=>{
    const form=foldCard(parent,'새 학급 만들기',open);
    const name=field(form,'학급명','name'),grade=field(form,'학년','grade','','select'),section=field(form,'반','section');
    option(grade,'','선택 안 함');GRADE_OPTIONS.forEach(([v,label])=>option(grade,v,label));
    form.append(button('학급 저장',async()=>{const r=await api('class',{name:name.value,grade:grade.value,section:section.value});setClassId(r.id);await refresh();render('classes');notice('학급을 만들었습니다.');}));
  };
  const readRosterRow=s=>{
    const row=el('div',null,{className:'card roster-row'}),main=el('div',null,{className:'roster-main'});
    add(main,el('span',s.number,{className:'roster-number'}),el('strong',s.name,{className:'roster-name'}));
    if(s.login)main.append(el('span','학생 ID: '+s.login,{className:'roster-login'}));
    row.append(main);return row;
  };
  await coteacherReceivedInvites(parent);
  if(!classId){classForm(true);await archivedCard();coteacherSharedClasses(parent);return;}
  if(classes.find(c=>c.id===classId)?.owner===false){
    classForm(classes.length===0);
    const roster=card(parent,'학생 목록 · 공동 학급');
    (await api('students?class_id='+classId)).forEach(s=>roster.append(readRosterRow(s)));
    empty(roster,"학생 계정과 명부 변경은 대표 교사가 관리합니다. 내 권한은 아래 '나와 공유된 학급'에서 확인하세요.");
    coteacherSharedClasses(parent);return;
  }
  const member=card(parent,'학생 등록');
  const inline=el('div',null,{className:'inline-form'});
  const number=field(inline,'번호','number'),studentName=field(inline,'이름','name');
  inline.append(button('학생 등록·접속 정보 발급',async()=>{
    const r=await api('student',{class_id:classId,name:studentName.value,number:number.value});
    await render('classes');
    const guidance=isCloudMode()?'온라인 학생 로그인 QR은 로그인 화면만 엽니다. 이 정보를 학생에게 안전하게 전달해 주세요.':'접속 코드는 이때만 표시됩니다. 학생에게 안전하게 전달해 주세요.';
    credentialModal('학생 접속 정보 발급','학생 ID: '+r.login+'\n접속 코드: '+r.code+'\n'+guidance);
  }));
  member.append(inline);
  let csvCard=null;
  if(isCloudMode()){
    const holder=el('div'),importer=foldCard(holder,'학생 명부 CSV 가져오기');
    csvCard=importer.parentElement;
    empty(importer,'UTF-8 CSV의 이름·번호 열을 선택해 먼저 미리보기합니다. UTF-8과 한글(EUC-KR) CSV를 읽을 수 있습니다. 미리보기에서는 명부가 바뀌지 않으며, 오류·충돌 행을 고치고 확인해야 반영됩니다.');
    const fileInput=field(importer,'CSV 파일','rosterCsv','','file');
    fileInput.accept='.csv,text/csv';
    const mappingRow=el('div',null,{className:'grid'});
    const nameColumn=el('select',null,{name:'rosterNameColumn'});
    const numberColumn=el('select',null,{name:'rosterNumberColumn'});
    const nameWrap=el('label','이름 열'); nameWrap.append(nameColumn);
    const numberWrap=el('label','번호 열'); numberWrap.append(numberColumn);
    add(mappingRow,nameWrap,numberWrap);importer.append(mappingRow);
    const importStatus=el('p','',{className:'muted'});importStatus.setAttribute('role','status');importStatus.setAttribute('aria-live','polite');
    const previewBox=el('div');const confirmWrap=el('label');const confirmBox=el('input',null,{type:'checkbox'});
    confirmWrap.append(confirmBox,document.createTextNode(' 미리보기 결과를 확인했고 이 명부를 반영합니다.'));
    const previewBtn=button('명부 미리보기',async()=>{await runPreview();},true);
    const applyBtn=button('명부에 반영',async()=>{await applyImport();},true);applyBtn.disabled=true;
    add(importer,previewBtn,importStatus,previewBox,confirmWrap,applyBtn);
    let csvText='',preview=null,loading=false;

    function csvHeaders(text){
      const source=text.replace(/^\ufeff/,''),cells=[];let cell='',quoted=false;
      for(let i=0;i<source.length;i++){
        const char=source[i];
        if(quoted){
          if(char==='"'){
            if(source[i+1]==='"'){cell+='"';i++;}
            else quoted=false;
          }else cell+=char;
        }else if(char==='"')quoted=true;
        else if(char===','){cells.push(cell);cell='';}
        else if(char==='\n'||char==='\r'){if(char==='\r'&&source[i+1]==='\n')i++;break;}
        else cell+=char;
      }
      cells.push(cell);
      return cells.map(value=>value.trim()).filter(Boolean).slice(0,50);
    }
    function fillColumns(select,headers){
      const previous=select.value;select.replaceChildren();option(select,'','자동 감지');
      headers.forEach(header=>option(select,header,header));
      if(headers.includes(previous))select.value=previous;
    }
    function mappingPayload(){
      const mapping={};if(nameColumn.value)mapping.name=nameColumn.value;if(numberColumn.value)mapping.number=numberColumn.value;return mapping;
    }
    function resetPreview(){
      preview=null;applyBtn.disabled=true;confirmBox.checked=false;previewBox.replaceChildren();
    }
    function renderPreview(result){
      previewBox.replaceChildren();
      const summary=el('p',`${result.total_rows}행 · 새로 추가 ${result.new_rows} · 이미 있음 ${result.existing_rows} · 충돌 ${result.conflict_rows} · 오류 ${result.error_rows}`);
      previewBox.append(summary);
      previewBox.append(el('p',`이름 열: ${result.mapping.name||'-'} · 번호 열: ${result.mapping.number||'-'}`,{className:'muted'}));
      result.preview_rows.forEach(row=>{
        const labels={new:'새로 추가',existing:'이미 있음(건너뜀)',conflict:'충돌',error:'오류'};
        previewBox.append(el('p',`${row.line}행 · ${row.name||'(이름 없음)'} · ${row.number||'번호 없음'} · ${labels[row.status]||statusText(row.status)}`));
      });
      if(result.errors.length){
        const list=el('div',null,{className:'muted'});
        result.errors.forEach(row=>{
          list.append(el('p',`${row.line}행: `+row.errors.map(error=>error.message).join(' / ')));
        });
        previewBox.append(list);
      }
      const ready=result.new_rows>0&&result.error_rows===0&&result.conflict_rows===0;
      applyBtn.disabled=!ready;
      importStatus.textContent=ready?'미리보기를 확인한 뒤 아래 확인란을 선택하고 반영해 주세요.':'오류·충돌 행을 CSV에서 고친 뒤 다시 미리보기해 주세요.';
    }
    async function runPreview(){
      if(loading)return;
      if(!csvText){importStatus.textContent='먼저 CSV 파일을 선택해 주세요.';return;}
      loading=true;resetPreview();importStatus.textContent='명부를 확인하는 중입니다.';
      try{
        preview=await api('roster-import-preview',{class_id:classId,csv_text:csvText,mapping:mappingPayload()});
        renderPreview(preview);
      }catch(error){importStatus.textContent=error.message||'미리보기를 만들지 못했습니다.';}
      finally{loading=false;}
    }
    async function applyImport(){
      if(!preview){importStatus.textContent='먼저 미리보기를 확인해 주세요.';return;}
      if(!confirmBox.checked){importStatus.textContent='미리보기 결과를 확인했다는 확인란을 선택해 주세요.';return;}
      if(!await appConfirm(`${preview.new_rows}명의 새 학생을 이 학급 명부에 추가할까요? 이미 있는 학생은 건너뜁니다.`,{okLabel:'추가하기'}))return;
      loading=true;importStatus.textContent='명부에 반영하는 중입니다.';
      try{
        const result=await api('roster-import-apply',{class_id:classId,csv_text:csvText,mapping:mappingPayload(),confirm:true,preview_digest:preview.preview_digest});
        const lines=result.credentials.map(item=>`${item.number||'-'} · ${item.login} · ${item.code}`);
        preview=null;applyBtn.disabled=true;confirmBox.checked=false;
        credentialModal('CSV 명부 반영 완료',`새 학생 ${result.created_count}명을 추가했습니다. 이미 있던 ${result.skipped_existing}명은 건너뛰었습니다.\n\n번호 · 학생 ID · 접속 코드\n`+lines.join('\n')+'\n\n접속 코드는 이 화면에서만 확인할 수 있습니다. 안전하게 전달한 뒤 닫아 주세요.',()=>render('classes'));
      }catch(error){importStatus.textContent=error.message||'명부를 반영하지 못했습니다.';}
      finally{loading=false;}
    }
    fileInput.onchange=async()=>{
      resetPreview();csvText='';importStatus.textContent='';
      const selected=fileInput.files?.[0];
      if(!selected)return;
      if(selected.size>512*1024){importStatus.textContent='CSV 파일은 512KB 이하만 가져올 수 있습니다.';fileInput.value='';return;}
      let buffer;
      try{buffer=await selected.arrayBuffer();}
      catch{
        resetPreview();csvText='';fileInput.value='';
        importStatus.textContent='CSV 파일을 읽지 못했습니다.';
        return;
      }
      let readAsEucKr=false;
      try{
        // Strict UTF-8 first; a malformed sequence falls back to strict EUC-KR
        // (CP949 in browsers). Only when both fail is the file rejected, before
        // any preview/apply request or garbled preview.
        csvText=new TextDecoder('utf-8',{fatal:true}).decode(buffer);
      }catch{
        try{
          csvText=new TextDecoder('euc-kr',{fatal:true}).decode(buffer);
          readAsEucKr=true;
        }catch{
          resetPreview();csvText='';fileInput.value='';
          importStatus.textContent="CSV 파일을 읽지 못했습니다. 엑셀에서 'CSV UTF-8'로 다시 저장해 보세요.";
          return;
        }
      }
      const encodingNote=readAsEucKr?'한글(EUC-KR) 파일로 읽었습니다. ':'';
      const headers=csvHeaders(csvText);
      fillColumns(nameColumn,headers);fillColumns(numberColumn,headers);
      const nameAliases=['이름','성명','학생명','학생 이름'],numberAliases=['번호','학번','반번호','학생번호'];
      nameColumn.value=headers.find(header=>nameAliases.includes(header))||'';
      numberColumn.value=headers.find(header=>numberAliases.includes(header))||'';
      if(!headers.length){importStatus.textContent=encodingNote+'CSV 첫 줄에서 열 이름을 찾지 못했습니다.';return;}
      importStatus.textContent=encodingNote+'열 이름을 확인하고 미리보기를 눌러 주세요.';
    };
  }
  const box=card(parent,'학생 목록'),rosterList=el('div',null,{className:'roster-list'}),students=await api('students?class_id='+classId);
  const heading=box.querySelector('h2');if(heading)heading.append(el('span',students.length+'명',{className:'roster-count'}));
  if(isCloudMode()&&students.length)box.append(button('접속 코드 카드 인쇄',()=>showCodeCards(classId),true));
  box.append(rosterList);
  students.forEach(s=>{
    const row=readRosterRow(s),manage=el('details',null,{className:'roster-manage'});
    manage.append(el('summary','관리'));
    const n=field(manage,'번호','number',s.number),name=field(manage,'이름','name',s.name);
    const actions=[button('수정 저장',async()=>{await api('student',{id:s.id,class_id:classId,name:name.value,number:n.value});notice('학생 정보를 저장했습니다.');},true)];
    if(isCloudMode()){
      actions.push(button('접속 코드 보기',async()=>{
        const r=await api('account',{action:'view-code',class_id:classId,student_id:s.id});
        if(r.reset_required){credentialModal('숫자 접속 코드 재설정 필요','학생 ID: '+r.login+'\n이 계정은 숫자 코드 도입 전에 만들어져 기존 코드를 확인할 수 없습니다. 학생에게 새 숫자 코드를 발급하려면 “접속 코드 재설정”을 선택하세요.');return;}
        credentialModal('학생 접속 정보','학생 ID: '+r.login+'\n숫자 접속 코드: '+r.code+'\n학생에게 안전하게 전달해 주세요.');
      },true),button('접속 코드 재설정',async()=>{
        if(!await appConfirm('새 6자리 숫자 코드로 변경할까요? 기존 코드는 즉시 사용할 수 없게 됩니다. 이미 로그인된 기기는 다시 로그인할 때 새 코드가 필요합니다.',{okLabel:'코드 변경',danger:true}))return;
        const r=await api('account',{action:'reissue',class_id:classId,student_id:s.id});
        credentialModal('학생 접속 코드 재설정','학생 ID: '+r.login+'\n새 숫자 접속 코드: '+r.code+'\n학생에게 안전하게 전달해 주세요.');
      },true));
    }else{
      actions.push(button('접속 코드 재발급',async()=>{
        if(!await appConfirm('이 학생의 기존 로그인을 종료하고 코드를 재발급할까요?',{okLabel:'재발급',danger:true}))return;
        const r=await api('account',{action:'reissue',class_id:classId,student_id:s.id});
        credentialModal('학생 접속 코드 재발급','학생 ID: '+r.login+'\n새 코드: '+r.code+'\n한 번만 표시됩니다.');
      },true));
    }
    const stop=button('학생 로그인 정지',async()=>{
      if(!await appConfirm('학생 로그인을 정지할까요? 답안은 보존됩니다.',{okLabel:'정지',danger:true}))return;
      await api('account',{action:'deactivate',class_id:classId,student_id:s.id});notice('학생 로그인을 정지했습니다.');
    },true);
    stop.className+=' danger-action';
    actions.push(stop);
    let observationHolder=null;
    actions.splice(1,0,button('관찰 기록 쓰기',async()=>{
      if(observationHolder){observationHolder.hidden=!observationHolder.hidden;return;}
      observationHolder=el('div',null,{className:'roster-observation'});
      const label=s.number+'번 '+s.name;
      observationForm(observationHolder,{classId,studentId:s.id,studentLabel:label,onSaved:result=>notice((result&&result.is_public?'관찰 기록을 저장했습니다. 학생·보호자에게 공개됩니다.':'관찰 기록을 저장했습니다. 교사만 볼 수 있습니다.')+' 성장 기록·생기부 → 근거 타임라인에서 볼 수 있습니다.')});
      manage.append(observationHolder);
    },true));
    manage.append(...actions);
    row.append(manage);
    rosterList.append(row);
  });
  if(!students.length)empty(box,'아직 등록한 학생이 없습니다. 위에서 번호와 이름을 입력해 등록해 주세요.');
  if(csvCard)parent.append(csvCard);
  // 학생별 처리 근거와 허용 기록: 처음 펼칠 때 읽는다. 읽다 실패하면 이 카드 안에만 오류 글을 둔다.
  if(typeof processingPermissionsSection==='function'){
    const processing=foldCard(parent,'학생별 처리 근거와 허용 기록',manageRequest==='processing');
    const processingLoad=lazyFold(processing,()=>processingPermissionsSection(processing));
    if(manageRequest==='processing'){await processingLoad;processing.scrollIntoView?.({block:'start'});}
  }
  classForm(classes.length===0);
  const ownRoom=classes.find(c=>c.id===classId);
  if(ownRoom)await classManageCard(ownRoom);
  coteacherSharedClasses(parent);
}
function gameContentReturnUrl(){
  const room = gameContentReturn && /^[A-Za-z0-9_-]{1,128}$/.test(gameContentReturn.classId || '') ? '?class_id=' + encodeURIComponent(gameContentReturn.classId) : '';
  return (isCloudMode() ? '/game-content-teacher.html' : 'game-content.html') + room;
}
function drawGameContentReturnBanner(parent){
  if(!gameContentReturn) return;
  const banner = el('div', null, {className:'coteacher-banner game-content-return-banner', role:'status'});
  add(banner, el('p', '게임 문항 세트에 쓸 문항을 만드는 중이에요. 자동 채점 문항(선택형·OX·단답형 등)을 만든 뒤 돌아가세요.'),
    button('문항 세트로 돌아가기', () => { const url = gameContentReturnUrl(); gameContentReturn = null; return navigateTo(url); }, true),
    button('닫기', () => { gameContentReturn = null; banner.remove(); }, true));
  parent.append(banner);
}
async function problemView(parent) {
  drawGameContentReturnBanner(parent);
  const drafts=await api('drafts');
  const templates=await api('library?kind=rubric');
  const list=card(parent,'문제은행'),filterBar=el('div',null,{className:'problem-filters'});
  const topActions=el('div',null,{className:'problem-list-actions'});
  list.append(topActions);
  let currentFields=null;
  topActions.append(button('새 문제 만들기',()=>editor()));
  topActions.append(button('AI로 문항 초안 만들기', () => openAIAuthoringModal(parent, editor, () => (!editorBox.hidden&&currentFields)?{grade:currentFields.grade.value,subject:currentFields.subject.value}:{grade:'',subject:''}), true));
  if(drafts.length){
    const draftRow=el('div',null,{className:'problem-list-actions problem-draft-actions'});
    drafts.forEach(d=>draftRow.append(button('임시저장 불러오기 · '+(d.document.problem?.title||'제목 없음'),()=>editor({...d.document.problem,rubrics:d.document.rubrics,learning:d.document.learning}),true)));
    list.append(draftRow);
  }
  const search=field(filterBar,'제목·교과·학년·단원 검색','search');
  // Classification filters pick from the values the saved problems actually use.
  const gradeLabel=v=>(GRADE_OPTIONS.find(([k])=>k===v)||[v,v])[1];
  const gradeRank=v=>{const i=GRADE_OPTIONS.findIndex(([k])=>k===v);return i<0?GRADE_OPTIONS.length:i;};
  const subjectRank=v=>{const i=SUBJECT_OPTIONS.indexOf(v);return i<0?SUBJECT_OPTIONS.length:i;};
  const usedValues=key=>[...new Set(problems.map(p=>String(p[key]??'')).filter(Boolean))];
  const gradeFilter=field(filterBar,'학년 분류','gradeFilter','','select'),subjectFilter=field(filterBar,'교과 분류','subjectFilter','','select'),unitFilter=field(filterBar,'단원 분류','unitFilter');
  option(gradeFilter,'','전체');usedValues('grade').sort((x,y)=>gradeRank(x)-gradeRank(y)||x.localeCompare(y,'ko')).forEach(v=>option(gradeFilter,v,gradeLabel(v)));
  option(subjectFilter,'','전체');usedValues('subject').sort((x,y)=>subjectRank(x)-subjectRank(y)||x.localeCompare(y,'ko')).forEach(v=>option(subjectFilter,v,v));
  list.append(filterBar);
  const results=el('div',null,{className:'problem-results'}); list.append(results);
  const draw=()=>{results.replaceChildren();problems.filter(p=>[p.title,p.subject,p.grade,p.unit].join(' ').includes(search.value)&&(!gradeFilter.value||String(p.grade)===gradeFilter.value)&&p.subject.includes(subjectFilter.value)&&String(p.unit||'').includes(unitFilter.value)).forEach(p=>{
    const row=el('div',null,{className:'card problem-row'}),main=el('div',null,{className:'problem-row-main'});
    main.append(el('strong',p.title),el('p',[p.subject,p.grade?p.grade+'학년':'',p.unit].filter(Boolean).join(' · '),{className:'muted'}));
    const actions=el('div',null,{className:'problem-row-actions'});
    actions.append(button('수정',()=>editor(p),true),button('과제로 내기',()=>{assignPreset={problemId:p.id};return render('assignments');},true));
    const archive=button('보관',async()=>{if(!await appConfirm('문제를 문제은행에서 보관할까요? 기존 배포·답안은 유지됩니다.',{okLabel:'보관'}))return;await api('problem-archive',{problem_id:p.id});await refresh();await render('problems');},true);
    archive.className+=' danger-action';actions.append(archive);
    add(row,main,actions);results.append(row);
  });};
  search.oninput=gradeFilter.oninput=subjectFilter.oninput=unitFilter.oninput=draw;draw();
  // Archived problems load once, the first time the fold opens, and never add a second card.
  const archiveFold=el('details',null,{className:'problem-archive-fold'});
  archiveFold.append(el('summary','보관된 문제·이전 버전'));
  const archiveBody=el('div',null,{className:'problem-archive-body'});archiveFold.append(archiveBody);
  let archiveLoaded=false,archiveLoading=false;
  archiveFold.ontoggle=()=>{
    if(!archiveFold.open||archiveLoaded||archiveLoading)return;
    archiveLoading=true;
    Promise.resolve().then(async()=>{
      const old=await api('archived-problems');
      archiveBody.replaceChildren();
      if(!old.length)empty(archiveBody,'보관된 문제가 없습니다.');
      old.forEach(p=>add(archiveBody,el('p',p.title+' · 버전 '+p.version),button('복원',async()=>{await api('problem-archive',{problem_id:p.id,restore:true});await refresh();await render('problems');},true)));
      archiveLoaded=true;
    }).catch(showError).finally(()=>{archiveLoading=false;});
  };
  list.append(archiveFold);
  const editorBox=card(parent,'문제 출제');editorBox.className+=' problem-editor-card';editorBox.hidden=true;
  function fold(parent,title,open=false){
    const details=el('details',null,{className:'problem-fold'});details.open=!!open;
    details.append(el('summary',title));
    const body=el('div',null,{className:'problem-fold-body'});details.append(body);parent.append(details);
    return body;
  }
  function editor(p={}) {
    editorBox.hidden=false;
    const head=el('div',null,{className:'problem-editor-head'});
    head.append(el('h2',p.id?'문제 수정 (배포 기록 유지)':'새 문제'),button('닫기',()=>{editorBox.hidden=true;editorBox.replaceChildren();currentFields=null;},true));
    editorBox.replaceChildren(head);
    const fields={};currentFields=fields;
    // 1. Basic information.
    fields.title=field(editorBox,'제목','title',p.title||'');
    fields.grade=field(editorBox,'학년','grade','','select');
    option(fields.grade,'','선택 안 함');GRADE_OPTIONS.forEach(([v,label])=>option(fields.grade,v,label));
    const savedGrade=p.grade===undefined||p.grade===null?'':String(p.grade);
    if(savedGrade&&!GRADE_OPTIONS.some(([v])=>v===savedGrade))option(fields.grade,savedGrade,savedGrade);
    fields.grade.value=savedGrade;
    fields.subject=field(editorBox,'교과 (목록에서 고르거나 직접 입력)','subject',p.subject||'');
    const subjectListId='problem-subject-options';
    fields.subject.setAttribute('list',subjectListId);
    const subjectList=el('datalist',null,{id:subjectListId});SUBJECT_OPTIONS.forEach(s=>subjectList.append(el('option',null,{value:s})));editorBox.append(subjectList);
    fields.unit=field(editorBox,'단원','unit',p.unit||'');
    // 2. Question type and points (the type box holds the points field).
    fields.question_type=field(editorBox,'문항 유형','question_type','','select');
    [['essay','서술형·논술형 (기본)'],['true_false','진위형 (O/X)'],['multiple_choice','선다형 (단일 선택)'],['matching','연결형'],['ordering','배열형'],['short_answer','단답형'],['fill_in_blank','괄호형 빈칸']].forEach(([v,label])=>option(fields.question_type,v,label));
    fields.question_type.value=p.question_type||'essay';

    const qtypeBox=el('div',null,{className:'qtype-config-box'});
    editorBox.append(qtypeBox);
    let currentConfig = (typeof p.question_config === 'string' ? JSON.parse(p.question_config || '{}') : p.question_config) || {};

    function drawQTypeEditor() {
      const type = fields.question_type.value;
      qtypeBox.replaceChildren();
      if (type === 'essay') {
        qtypeBox.hidden = true;
        return;
      }
      qtypeBox.hidden = false;
      const defaultScore = (type === 'matching' ? ((currentConfig.pairs?.length || 2) * (currentConfig.points_per_pair || 2)) : 5);
      const initialPoints = Number(currentConfig.max_score ?? currentConfig.points ?? defaultScore);
      currentConfig.max_score = initialPoints;
      currentConfig.points = initialPoints;
      const pointsField = field(qtypeBox, '문항 배점 (점)', 'q_points', initialPoints, 'number');
      pointsField.min = 1; pointsField.max = 1000;
      pointsField.oninput = () => {
        const val = Number(pointsField.value);
        currentConfig.points = val;
        currentConfig.max_score = val;
      };

      if (type === 'true_false') {
        const sel = field(qtypeBox, '정답', 'q_tf_ans', '', 'select');
        option(sel, 'true', '참 (O)');
        option(sel, 'false', '거짓 (X)');
        sel.value = currentConfig.correct_answer === false ? 'false' : 'true';
        sel.onchange = () => { currentConfig.correct_answer = sel.value === 'true'; };
        currentConfig.correct_answer = sel.value === 'true';
        const exp = field(qtypeBox, '해설 (선택)', 'q_tf_exp', currentConfig.explanation || '', 'textarea');
        exp.oninput = () => { currentConfig.explanation = exp.value; };
      } else if (type === 'multiple_choice') {
        qtypeBox.append(el('p', '보기를 2~6개 작성하고 정답을 하나 선택하세요.', {className: 'muted'}));
        const optList = el('div');
        qtypeBox.append(optList);
        currentConfig.options = Array.isArray(currentConfig.options) && currentConfig.options.length ? currentConfig.options : [
          {id: 'opt_1', text: '보기 1'}, {id: 'opt_2', text: '보기 2'}
        ];
        if (!currentConfig.correct_option_id && currentConfig.options.length) {
          currentConfig.correct_option_id = currentConfig.options[0].id;
        }
        function drawOpts() {
          optList.replaceChildren();
          currentConfig.options.forEach((opt, idx) => {
            const row = el('div', null, {className: 'qtype-choice-item'});
            const rdo = el('input', null, {type: 'radio', name: 'correct_opt'});
            rdo.checked = opt.id === currentConfig.correct_option_id;
            rdo.onchange = () => { currentConfig.correct_option_id = opt.id; };
            const txt = el('input', null, {type: 'text', value: opt.text || ''});
            txt.placeholder = '보기 ' + (idx + 1);
            txt.oninput = () => { opt.text = txt.value; };
            add(row, rdo, el('span', '정답'), txt);
            if (currentConfig.options.length > 2) {
              row.append(button('삭제', () => {
                currentConfig.options.splice(idx, 1);
                if (currentConfig.correct_option_id === opt.id) {
                  currentConfig.correct_option_id = currentConfig.options[0]?.id;
                }
                drawOpts();
              }, true));
            }
            optList.append(row);
          });
        }
        drawOpts();
        if (currentConfig.options.length < 6) {
          qtypeBox.append(button('보기 추가', () => {
            if (currentConfig.options.length >= 6) return;
            const newId = 'opt_' + (currentConfig.options.length + 1) + '_' + Math.random().toString(36).slice(2, 6);
            currentConfig.options.push({id: newId, text: ''});
            drawOpts();
          }, true));
        }
      } else if (type === 'matching') {
        qtypeBox.append(el('p', '왼쪽 항목과 오른쪽 항목의 정답 연결 쌍을 작성하세요 (2~8개).', {className: 'muted'}));
        const pairList = el('div');
        qtypeBox.append(pairList);
        if (currentConfig.left_items && currentConfig.right_items && Array.isArray(currentConfig.pairs) && currentConfig.pairs[0]?.left_id) {
          const lMap = Object.fromEntries(currentConfig.left_items.map(it => [it.id, it.text]));
          const rMap = Object.fromEntries(currentConfig.right_items.map(it => [it.id, it.text]));
          currentConfig.pairs = currentConfig.pairs.map(p => ({
            left_text: lMap[p.left_id] || p.left_id,
            right_text: rMap[p.right_id] || p.right_id
          }));
        }
        currentConfig.pairs = Array.isArray(currentConfig.pairs) && currentConfig.pairs.length ? currentConfig.pairs : [
          {left_text: '항목 1', right_text: '설명 1'}, {left_text: '항목 2', right_text: '설명 2'}
        ];
        function drawPairs() {
          pairList.replaceChildren();
          currentConfig.pairs.forEach((pair, idx) => {
            const row = el('div', null, {className: 'qtype-pair-item'});
            const leftInput = el('input', null, {type: 'text', value: pair.left_text || ''});
            leftInput.placeholder = '왼쪽 항목 ' + (idx + 1);
            leftInput.oninput = () => { pair.left_text = leftInput.value; };
            const rightInput = el('input', null, {type: 'text', value: pair.right_text || ''});
            rightInput.placeholder = '오른쪽 연결 항목 ' + (idx + 1);
            rightInput.oninput = () => { pair.right_text = rightInput.value; };
            add(row, leftInput, el('span', '↔'), rightInput);
            if (currentConfig.pairs.length > 2) {
              row.append(button('삭제', () => {
                currentConfig.pairs.splice(idx, 1);
                drawPairs();
              }, true));
            }
            pairList.append(row);
          });
        }
        drawPairs();
        if (currentConfig.pairs.length < 8) {
          qtypeBox.append(button('연결 쌍 추가', () => {
            if (currentConfig.pairs.length >= 8) return;
            currentConfig.pairs.push({left_text: '', right_text: ''});
            drawPairs();
          }, true));
        }
      } else if (type === 'ordering') {
        qtypeBox.append(el('p', '올바른 순서대로 항목을 나열하세요 (2~8개). 학생에게는 섞여서 출제됩니다.', {className: 'muted'}));
        const orderList = el('div');
        qtypeBox.append(orderList);
        currentConfig.items = Array.isArray(currentConfig.items) && currentConfig.items.length ? currentConfig.items : [
          {text: '첫 번째 단계'}, {text: '두 번째 단계'}
        ];
        function drawOrders() {
          orderList.replaceChildren();
          currentConfig.items.forEach((item, idx) => {
            const row = el('div', null, {className: 'qtype-order-item'});
            add(row, el('strong', (idx + 1) + '. '));
            const txt = el('input', null, {type: 'text', value: item.text || ''});
            txt.placeholder = '항목 ' + (idx + 1);
            txt.oninput = () => { item.text = txt.value; };
            row.append(txt);
            if (idx > 0) row.append(button('▲', () => { [currentConfig.items[idx-1], currentConfig.items[idx]] = [currentConfig.items[idx], currentConfig.items[idx-1]]; drawOrders(); }, true));
            if (idx < currentConfig.items.length - 1) row.append(button('▼', () => { [currentConfig.items[idx], currentConfig.items[idx+1]] = [currentConfig.items[idx+1], currentConfig.items[idx]]; drawOrders(); }, true));
            if (currentConfig.items.length > 2) row.append(button('삭제', () => { currentConfig.items.splice(idx, 1); drawOrders(); }, true));
            orderList.append(row);
          });
        }
        drawOrders();
        if (currentConfig.items.length < 8) {
          qtypeBox.append(button('항목 추가', () => {
            if (currentConfig.items.length >= 8) return;
            currentConfig.items.push({text: ''});
            drawOrders();
          }, true));
        }
      } else if (type === 'short_answer') {
        const can = field(qtypeBox, '기준 정답 (필수)', 'q_canonical', currentConfig.canonical_answer || '', 'text');
        can.oninput = () => { currentConfig.canonical_answer = can.value; };
        const acc = field(qtypeBox, '추가 인정 답안 (줄바꿈으로 구분)', 'q_acceptable', (currentConfig.acceptable_answers || []).join('\n'), 'textarea');
        acc.oninput = () => { currentConfig.acceptable_answers = acc.value.split('\n').map(s=>s.trim()).filter(Boolean); };
        const cs = field(qtypeBox, '영문 대소문자 구분', 'q_case', '', 'checkbox');
        cs.checked = currentConfig.case_sensitive === true;
        cs.onchange = () => { currentConfig.case_sensitive = cs.checked; };
      } else if (type === 'fill_in_blank') {
        qtypeBox.append(el('p', '문제 내용 본문에 (      ) 또는 [[blank:b1]] 형태로 빈칸을 넣으세요.', {className: 'muted'}));
        qtypeBox.append(button('본문에 빈칸 (      ) 삽입', () => {
          const bodyEl = fields.body;
          if (bodyEl) {
            const blankText = '(      )';
            const start = bodyEl.selectionStart ?? bodyEl.value.length;
            const end = bodyEl.selectionEnd ?? bodyEl.value.length;
            const val = bodyEl.value;
            bodyEl.value = val.substring(0, start) + blankText + val.substring(end);
            bodyEl.selectionStart = bodyEl.selectionEnd = start + blankText.length;
            bodyEl.focus();
            if (typeof Event !== 'undefined' && typeof bodyEl.dispatchEvent === 'function') {
              try { bodyEl.dispatchEvent(new Event('input')); } catch(e) {}
            }
          }
        }, true));
        const blankList = el('div');
        qtypeBox.append(blankList);
        currentConfig.blanks = Array.isArray(currentConfig.blanks) && currentConfig.blanks.length ? currentConfig.blanks : [
          {id: 'b1', canonical_answer: '', acceptable_answers: [], points: 5}
        ];
        function drawBlanks() {
          blankList.replaceChildren();
          currentConfig.blanks.forEach((b, idx) => {
            const row = el('div', null, {className: 'qtype-blank-item'});
            add(row, el('strong', '빈칸 ' + (idx + 1) + ' (' + (b.id || ('b' + (idx + 1))) + ')'));
            const can = el('input', null, {type: 'text', value: b.canonical_answer || ''});
            can.placeholder = '기준 정답';
            can.oninput = () => { b.canonical_answer = can.value; };
            const acc = el('input', null, {type: 'text', value: (b.acceptable_answers || []).join(', ')});
            acc.placeholder = '추가 인정(쉼표 구분)';
            acc.oninput = () => { b.acceptable_answers = acc.value.split(',').map(s=>s.trim()).filter(Boolean); };
            const pts = el('input', null, {type: 'number', value: b.points ?? 5});
            if (pts.style) pts.style.width = '70px'; pts.min = 1; pts.max = 1000;
            pts.oninput = () => { b.points = Number(pts.value); };
            add(row, can, acc, pts, el('span', '점'));
            if (currentConfig.blanks.length > 1) {
              row.append(button('삭제', () => { currentConfig.blanks.splice(idx, 1); drawBlanks(); }, true));
            }
            blankList.append(row);
          });
        }
        drawBlanks();
        if (currentConfig.blanks.length < 10) {
          qtypeBox.append(button('빈칸 추가', () => {
            if (currentConfig.blanks.length >= 10) return;
            const newId = 'b' + (currentConfig.blanks.length + 1);
            currentConfig.blanks.push({id: newId, canonical_answer: '', acceptable_answers: [], points: 5});
            drawBlanks();
          }, true));
        }
      }
    }
    fields.question_type.onchange = () => { drawQTypeEditor(); };
    drawQTypeEditor();

    // 3. Question body, then the folded extras.
    fields.body=field(editorBox,'문제 내용','body',p.body||'','textarea');
    const answerBody=fold(editorBox,'답안·힌트·메모',!!(p.model_answer||p.hint||p.teacher_memo));
    fields.model_answer=field(answerBody,'모범 답안 (교사만 열람)','model_answer',p.model_answer||'','textarea');
    fields.hint=field(answerBody,'학생용 힌트 (입력하면 공개)','hint',p.hint||'','textarea');
    fields.show_hint=field(answerBody,'학생에게 힌트 공개','show_hint','', 'checkbox');fields.show_hint.checked=p.show_hint!==false&&p.show_hint!==0;
    fields.teacher_memo=field(answerBody,'교사용 메모 (학생 비공개)','teacher_memo',p.teacher_memo||'','textarea');
    const moreBody=fold(editorBox,'더 많은 설정',!!p.char_limit||(!!p.evaluation_mode&&p.evaluation_mode!=='score'));
    fields.char_limit=field(moreBody,'글자 수 제한 (비우면 제한 없음)','char_limit',p.char_limit||'', 'number');fields.char_limit.min=1;fields.char_limit.max=50000;
    fields.evaluation_mode=field(moreBody,'평가 방식','evaluation_mode','','select');
    [['score','점수형'],['level','수준형'],['feedback','서술 피드백형']].forEach(([v,label])=>option(fields.evaluation_mode,v,label));
    fields.evaluation_mode.value=p.evaluation_mode||'score';

    const learning=typeof learningEditor==='function'?learningEditor(editorBox,p,()=>fields.subject.value):null;
    const rubricBox=el('div');editorBox.append(el('h3','평가 기준'),rubricBox);
    const rubricFields=[];
    function rubric(r={}) {
      const row=el('div',null,{className:'card'});
      const label=field(row,'평가 요소','label',r.label||''),score=field(row,'최고점','score',r.max_score??4,'number'),description=field(row,'교사용 판단 근거·수준별 안내','description',r.description||'','textarea');
      const studentDescription=field(row,'학생용 쉬운 기준 (정답을 직접 알려주지 않기)','student_description',r.student_description||'','textarea');
      if(learning)learning.bind(studentDescription);else studentDescription.parentElement.hidden=true;
      score.min=0;score.max=1000;score.step=1;
      const guide=field(row,'수준별 판단 근거 (예: 0:근거 없음, 한 줄에 한 점수)','guide',Object.entries(typeof r.level_guide==='string'?JSON.parse(r.level_guide):r.level_guide||{}).map(([k,v])=>k+':'+v).join('\n'),'textarea');
      const item={label,score,description,guide,studentDescription};rubricFields.push(item);
      row.append(button('항목 제거',()=>{rubricFields.splice(rubricFields.indexOf(item),1);row.remove();learning?.invalidate();},true));rubricBox.append(row);
    }
    (p.rubrics?.length?p.rubrics:[{}]).forEach(rubric);
    editorBox.append(button('평가 항목 추가',()=>{rubric();learning?.invalidate();},true));
    const toolsBody=fold(editorBox,'기준 불러오기·저장');
    const template=field(toolsBody,'평가 기준 템플릿','template','','select');option(template,'','선택하세요');templates.forEach(t=>option(template,t.id,t.title));
    toolsBody.append(button('템플릿 적용',()=>{const selected=templates.find(t=>t.id===template.value);if(!selected)return;rubricFields.splice(0);rubricBox.replaceChildren();selected.document.rubrics.forEach(rubric);if(selected.document.evaluation_mode)fields.evaluation_mode.value=selected.document.evaluation_mode;learning?.invalidate();},true));
    if(learning){const stages=field(toolsBody,'단계별 기준 예시','rubricStages','','select');option(stages,'3','3단계 · 0~2점');option(stages,'4','4단계 · 0~3점');
      toolsBody.append(button('단계별 예시 적용',async()=>{if(!learning.enabled())throw Error('학생용 쉬운 기준 사용을 먼저 선택해 주세요.');if(!await appConfirm('작성 중인 평가 항목을 단계별 예시로 바꿀까요? 저장된 과제는 유지됩니다.',{okLabel:'바꾸기'}))return;
        const count=Number(stages.value),guide=count===3?{'0':'확인할 수 있는 근거가 아직 없음','1':'근거 또는 설명 중 일부를 확인함','2':'근거와 설명의 연결을 확인함'}:{'0':'확인할 수 있는 근거가 아직 없음','1':'근거를 제시함','2':'근거와 설명을 연결함','3':'근거와 설명의 연결이 분명하고 한계도 살펴봄'};
        rubricFields.splice(0);rubricBox.replaceChildren();rubric({label:'근거로 설명하기',description:'수업 목표에 맞는 관찰 가능한 판단 근거로 수정하세요.',student_description:'내가 살펴본 것과 내 생각을 연결해 설명해 보아요.',max_score:count-1,level_guide:guide});fields.evaluation_mode.value='score';learning.invalidate();
      },true));}
    const templateName=field(toolsBody,'템플릿 이름','templateName');
    toolsBody.append(button('현재 기준을 템플릿으로 저장',async()=>{const d=document();await api('library-save',{kind:'rubric',title:templateName.value,document:{rubrics:d.rubrics,evaluation_mode:d.problem.evaluation_mode}});notice('템플릿을 저장했습니다. 다시 열면 선택할 수 있습니다.');},true));
    // New problems queue their attachments; they upload right after the first save returns an id.
    const pendingAttachments=typeof attachmentEditor==='function'?attachmentEditor(editorBox,p):null;
    function document(){
      const problem=Object.fromEntries(Object.entries(fields).map(([k,e])=>[k,e.value]));
      if(p.id)problem.id=p.id;
      problem.show_hint=fields.show_hint.checked;
      problem.char_limit=fields.char_limit.value?Number(fields.char_limit.value):null;
      problem.question_type=fields.question_type.value;
      let targetMaxScore = Number(currentConfig.max_score ?? currentConfig.points ?? 5);
      if (problem.question_type !== 'essay') {
        const qConfigToSave = { ...currentConfig };
        if (problem.question_type === 'matching') {
          const rawPairs = currentConfig.pairs || [];
          const synthLeft = [];
          const synthRight = [];
          const synthPairs = [];
          rawPairs.forEach((pair) => {
            const lid = 'ml_' + Math.random().toString(36).slice(2, 10);
            const rid = 'mr_' + Math.random().toString(36).slice(2, 10);
            synthLeft.push({id: lid, text: String(pair.left_text || pair.left || '').trim()});
            synthRight.push({id: rid, text: String(pair.right_text || pair.right || '').trim()});
            synthPairs.push({left_id: lid, right_id: rid});
          });
          const pairCount = Math.max(1, synthPairs.length);
          const pts = Math.max(1, Math.floor(targetMaxScore / pairCount) || 1);
          const totalPairPoints = pts * pairCount;
          targetMaxScore = Math.max(targetMaxScore, totalPairPoints);
          qConfigToSave.left_items = synthLeft;
          qConfigToSave.right_items = synthRight;
          qConfigToSave.pairs = synthPairs;
          qConfigToSave.points_per_pair = pts;
          qConfigToSave.max_score = targetMaxScore;
          qConfigToSave.points = targetMaxScore;
        } else if (problem.question_type === 'fill_in_blank') {
          let bIdx = 0;
          const blanks = (currentConfig.blanks || []).map(b => ({ ...b }));
          problem.body = (fields.body.value || '').replace(/\([ _\s]{2,}\)|（[ _\s]{2,}）|\(\s*\)/g, () => {
            const bid = blanks[bIdx]?.id || ('b' + (bIdx + 1));
            bIdx++;
            return `[[blank:${bid}]]`;
          });
          fields.body.value = problem.body;
          const totalBlankScore = blanks.reduce((acc, b) => acc + Number(b.max_score || b.points || 2), 0);
          targetMaxScore = Number(currentConfig.max_score || totalBlankScore);
          qConfigToSave.blanks = blanks;
          qConfigToSave.max_score = targetMaxScore;
          qConfigToSave.points = targetMaxScore;
        } else if (problem.question_type === 'short_answer') {
          qConfigToSave.case_sensitive = currentConfig.case_sensitive === true;
          qConfigToSave.max_score = targetMaxScore;
          qConfigToSave.points = targetMaxScore;
        } else {
          qConfigToSave.max_score = targetMaxScore;
          qConfigToSave.points = targetMaxScore;
        }
        problem.question_config = qConfigToSave;
      }
      let rubricsToSave = rubricFields.map(r=>({label:r.label.value,max_score:Number(r.score.value),description:r.description.value,student_description:learning?.enabled()?r.studentDescription.value:'',level_guide:Object.fromEntries(r.guide.value.split('\n').filter(Boolean).map(line=>{const index=line.indexOf(':');if(index<1)throw new Error('수준 기준은 점수:설명 형식으로 입력해 주세요.');return [line.slice(0,index).trim(),line.slice(index+1).trim()];}))}));
      if (problem.question_type !== 'essay' && (!rubricsToSave.length || (rubricsToSave.length === 1 && !rubricsToSave[0].label))) {
        rubricsToSave = [{
          label: '문항 배점',
          max_score: targetMaxScore,
          description: '문항 유형별 자동 채점 배점',
          student_description: '문항 배점',
          level_guide: {}
        }];
      }
      const data={problem,rubrics:rubricsToSave};
      const spec=learning?.document();if(spec)data.learning=spec;
      return data;
    }
    async function draft(){await api('problem-draft',{key:p.id||'new',document:document()});notice('문제 초안을 서버에 저장했습니다.');}
    const saveRow=el('div',null,{className:'problem-save-row'});
    const more=el('details',null,{className:'problem-more-actions'});more.append(el('summary','더보기'));
    const moreBody2=el('div',null,{className:'problem-more-body'});more.append(moreBody2);
    add(moreBody2,button('임시 저장',draft,true),button('미리보기',()=>{notice(fields.body.value+'\n총점: '+rubricFields.reduce((n,r)=>n+Number(r.score.value),0)+(learning?.enabled()?'\n학생용 기준:\n'+rubricFields.map(r=>r.studentDescription.value).join('\n'):''));},true),button('새 문제로 복제',async()=>save(null),true));
    add(saveRow,button('문제 저장',async()=>save(p.id)),button('저장 후 과제 내기',async()=>{const saved=await save(p.id);if(saved){assignPreset={problemId:typeof saved==='string'?saved:''};await render('assignments');}},true),more);
    editorBox.append(saveRow);
    editorBox.scrollIntoView?.({block:'start'});
    fields.title.focus?.();
    async function save(id) {
      notice('');
      const data=document();if(id)data.problem.id=id;else delete data.problem.id;
      if(!id&&p.id)data.clone_from=p.id;
      const queued=!id&&!p.id&&pendingAttachments?pendingAttachments.files():[];
      const saved=await api('problem',data);
      let attachProblem='';
      if(queued.length){
        if(!saved||!saved.id)attachProblem='저장 응답에 문제 번호가 없어 첨부를 올리지 못했습니다. 문제를 다시 열어 첨부해 주세요.';
        else for(const item of queued){
          try{await api('attachment-add',{problem_id:saved.id,name:item.name,mime:item.mime,base64:item.base64});}
          catch(error){attachProblem='첨부 올리기에 실패했습니다('+item.name+'): '+(error.message||error)+' 문제는 저장했으니 다시 열어 첨부해 주세요.';break;}
        }
      }
      await refresh();await render('problems');
      if(attachProblem){showError(new Error('문제는 저장했습니다. '+attachProblem));return false;}
      notice('문제를 저장했습니다. 이미 배포된 문제와 평가 기준은 유지됩니다.');
      // Saving an existing problem stores a new version under a new id, so prefer the server's id.
      return saved?.id||id||true;
    }
  }
  if(typeof problemShareSections==='function')await problemShareSections(parent);
}

async function openAIAuthoringModal(parent, editorCallback, current = () => ({grade: '', subject: ''})) {
  notice('');
  const root = $('workspace') || parent;
  const previousFocus = document.activeElement;
  // The standards are required (the server rejects drafts without them), so
  // check up front whether any in-use curriculum release exists.
  let noCurriculum = false;
  try {
    const rel = await api('curriculum');
    noCurriculum = Array.isArray(rel?.releases) && !rel.releases.some(r => !r.archived);
  } catch { noCurriculum = false; }
  const backdrop = el('div', null, {className: 'credential-modal-backdrop ai-authoring-backdrop'});
  const dialog = el('section', null, {className: 'credential-modal ai-authoring-modal', role: 'dialog', ariaModal: 'true', ariaLabel: 'AI로 문항 초안 만들기', tabIndex: -1});
  dialog.style.maxWidth = '850px';
  dialog.style.maxHeight = '90vh';
  dialog.style.overflowY = 'auto';

  const header = el('div', null, {className: 'ai-authoring-head', style: 'display:flex; justify-content:space-between; align-items:center; margin-bottom:16px; border-bottom:1px solid #e2e8f0; padding-bottom:8px;'});
  header.append(el('h2', 'AI로 문항 초안 만들기'), button('닫기', () => dismiss(), true));
  dialog.append(header);
  let goCurriculumBtn = null;
  if (noCurriculum) {
    const warn = el('div', null, {className: 'ai-authoring-warning', role: 'alert'});
    goCurriculumBtn = button('교육과정 자료 등록하러 가기', () => { dismiss(); render('curriculum'); });
    add(warn, el('p', '교육과정 자료가 없어 지금은 문항 초안을 만들 수 없습니다. 먼저 성취기준이 담긴 교육과정 자료를 등록해 주세요.', {className: 'ai-authoring-warning-text'}), goCurriculumBtn);
    dialog.append(warn);
  }

  const intro = el('p', '선생님이 검수한 공식 국가 교육과정 성취기준과 수업·탐구 자료를 기반으로 7가지 문항 초안을 생성합니다. 생성된 문항은 미발행 초안(draft)으로 편집기에 연동되며, 교사의 최종 점검을 거쳐야 배포할 수 있습니다.', {className: 'muted'});
  dialog.append(intro);
  dialog.append(el('p', classId
    ? '현재 선택 학급에 연결된 AI 초안 이력은 해당 학급의 확정된 보존 정책 미리보기 및 2인 승인 삭제에 포함됩니다. 자동 삭제는 하지 않습니다.'
    : '학급이 선택되지 않아 AI 초안 이력은 교사 계정에 연결됩니다. 자동 삭제는 하지 않으며, 교사가 이력을 직접 관리해야 합니다.',
    {className: 'muted'}));

  const formBox = el('div', null, {className: 'ai-authoring-form'});
  const GRADE_BAND_OPTIONS = ['초등 1~2학년', '초등 3~4학년', '초등 5~6학년'];
  const bandOfGrade = g => {
    const n = parseInt(g, 10);
    if (!(n >= 1 && n <= 6)) return '';
    return n <= 2 ? GRADE_BAND_OPTIONS[0] : n <= 4 ? GRADE_BAND_OPTIONS[1] : GRADE_BAND_OPTIONS[2];
  };
  let editing = {grade: '', subject: ''};
  try { editing = current() || editing; } catch { /* editor not open */ }
  const gradeBand = field(formBox, '학년군', 'authoringGradeBand', bandOfGrade(editing.grade) || '초등 3~4학년', 'text');
  const subject = field(formBox, '교과', 'authoringSubject', (editing.subject || '').trim() || '과학', 'text');
  gradeBand.setAttribute('list', 'ai-authoring-gradeband-options');
  subject.setAttribute('list', 'ai-authoring-subject-options');
  const bandList = el('datalist', null, {id: 'ai-authoring-gradeband-options'});
  GRADE_BAND_OPTIONS.forEach(v => bandList.append(el('option', null, {value: v})));
  const subjectOptionList = el('datalist', null, {id: 'ai-authoring-subject-options'});
  SUBJECT_OPTIONS.forEach(v => subjectOptionList.append(el('option', null, {value: v})));
  formBox.append(bandList, subjectOptionList);

  const qTypeField = field(formBox, '문항 유형', 'authoringQType', '', 'select');
  const questionTypeOptions = [
    ['essay', '서술형'],
    ['true_false', '진위형 (O/X)'],
    ['multiple_choice', '선다형 (객관식)'],
    ['matching', '연결형 (짝짓기)'],
    ['ordering', '배열형 (순서 맞추기)'],
    ['short_answer', '단답형'],
    ['fill_in_blank', '괄호형 빈칸 채우기']
  ];
  const questionTypeName = value => (questionTypeOptions.find(([v]) => v === value) || [])[1] || value || '문항';
  questionTypeOptions.forEach(([val, label]) => option(qTypeField, val, label));
  qTypeField.value = 'short_answer';

  const difficultyField = field(formBox, '난이도', 'authoringDifficulty', '', 'select');
  [['하', '하 (기초)'], ['중', '중 (표준)'], ['상', '상 (심화)']].forEach(([val, label]) => option(difficultyField, val, label));
  difficultyField.value = '중';

  const countField = field(formBox, '생성 문항 수 (1~5개)', 'authoringCount', 1, 'number');
  countField.min = 1; countField.max = 5;

  // Standards search & selection
  const stdSection = card(formBox, '연결할 성취기준 선택 (검수된 공식 기준)');
  const stdSearchInput = field(stdSection, '성취기준 검색 (코드 또는 내용 키워드)', 'stdSearch');
  const stdSearchResults = el('div', null, {style: 'max-height:160px; overflow-y:auto; margin:8px 0; border:1px solid #cbd5e1; border-radius:6px; padding:6px;'});
  stdSection.append(stdSearchResults);

  const selectedStandards = new Map();
  const selectedStdBadgeBox = el('div', null, {style: 'display:flex; flex-wrap:wrap; gap:6px; margin-top:8px;'});
  stdSection.append(el('strong', '선택된 성취기준:'), selectedStdBadgeBox);

  function updateSelectedBadges() {
    selectedStdBadgeBox.replaceChildren();
    if (selectedStandards.size === 0) {
      selectedStdBadgeBox.append(el('span', '선택된 성취기준이 없습니다. 아래 검색을 통해 하나 이상 선택해 주세요.', {className: 'muted'}));
      return;
    }
    selectedStandards.forEach((std, sid) => {
      const badge = el('span', `${std.code} (${std.subject}) `, {style: 'background:#e0e7ff; color:#3730a3; padding:3px 8px; border-radius:12px; font-size:12px; display:inline-flex; align-items:center; gap:4px;'});
      const removeBtn = el('button', '✕', {type: 'button', className: 'chip-remove', style: 'border:none; background:none; cursor:pointer; font-weight:bold; color:#4338ca;'});
      removeBtn.onclick = () => { selectedStandards.delete(sid); updateSelectedBadges(); };
      badge.append(removeBtn);
      selectedStdBadgeBox.append(badge);
    });
  }
  updateSelectedBadges();

  async function searchStandards() {
    stdSearchResults.replaceChildren(el('p', '성취기준 검색 중...', {className: 'muted'}));
    try {
      const q = stdSearchInput.value.trim();
      const res = await api(`curriculum?query=${encodeURIComponent(q)}&subject=${encodeURIComponent(subject.value.trim())}`);
      const list = res.standards || [];
      stdSearchResults.replaceChildren();
      if (list.length === 0) {
        stdSearchResults.append(el('p', '검색된 성취기준이 없습니다. [교육과정 자료] 메뉴에서 공식 교육과정 파일을 먼저 등록해 주세요.', {className: 'muted'}));
        return;
      }
      list.forEach(s => {
        const row = el('div', null, {style: 'display:flex; align-items:center; justify-content:space-between; padding:4px; border-bottom:1px solid #f1f5f9; font-size:13px;'});
        const label = el('span', `[${s.code}] ${s.body} (${s.grade_band})`);
        const addBtn = button('선택', () => {
          if (selectedStandards.size >= 5) {
            appAlert('성취기준은 한 번에 최대 5개까지 선택할 수 있습니다.');
            return;
          }
          selectedStandards.set(s.id, s);
          updateSelectedBadges();
        }, true);
        addBtn.style.padding = '2px 8px'; addBtn.style.fontSize = '12px';
        row.append(label, addBtn);
        stdSearchResults.append(row);
      });
    } catch (e) {
      stdSearchResults.replaceChildren(el('p', '성취기준 조회 실패: ' + e.message, {className: 'error'}));
    }
  }
  stdSearchInput.onkeydown = (e) => { if (e.key === 'Enter') { e.preventDefault(); searchStandards(); } };
  const stdSearchBtn = button('성취기준 조회하기', searchStandards, true);
  stdSection.append(stdSearchBtn);
  if (noCurriculum) {
    stdSearchBtn.disabled = true;
    stdSearchInput.disabled = true;
    stdSearchResults.replaceChildren(el('p', '등록된 교육과정 자료가 없어 성취기준을 조회할 수 없습니다.', {className: 'muted'}));
  } else searchStandards();

  // Source text & Requirements
  const sourceText = field(formBox, '제시문 / 탐구 활동 자료 (외부 AI 분석용 데이터)', 'authoringSource', '', 'textarea');
  sourceText.placeholder = '학생들이 읽고 풀이할 지문이나 실험·관찰 결과 텍스트를 입력하세요. (최대 10,000자)\n※ 개인정보(학생 이름, 연락처 등)는 전송 전 자동으로 마스킹됩니다.';

  const requirements = field(formBox, '교사 추가 지시 / 출제 요구사항', 'authoringRequirements', '', 'textarea');
  requirements.placeholder = '예: 실생활 증발 현상을 다루고, 3학년 학생이 이해하기 쉬운 친절한 문장으로 출제해 주세요. (최대 2,000자)';

  dialog.append(formBox);

  // Preview & Result sections
  const previewBox = card(dialog, '1단계: 전송 데이터 및 개인정보 검토 (Preview)');
  previewBox.hidden = true;

  const resultBox = card(dialog, '2단계: AI 문항 초안 결과 (Drafts)');
  resultBox.hidden = true;

  const previewBtn = button('1단계: 전송 데이터 및 개인정보 검토하기', async () => {
    if (selectedStandards.size === 0) {
      throw Error('연결할 성취기준을 하나 이상 선택해 주세요.');
    }
    const countVal = parseInt(countField.value, 10) || 1;
    if (countVal < 1 || countVal > 5) {
      throw Error('생성 문항 수는 1~5개 사이여야 합니다.');
    }

    previewBox.hidden = false;
    previewBox.replaceChildren(el('p', '전송 데이터 검토 준비 중...', {className: 'muted'}));

    const payload = {
      class_id: classId || null,
      subject: subject.value.trim(),
      grade_band: gradeBand.value.trim(),
      question_type: qTypeField.value,
      difficulty: difficultyField.value,
      count: countVal,
      standard_ids: Array.from(selectedStandards.keys()),
      source_text: sourceText.value.trim(),
      requirements: requirements.value.trim(),
    };

    const prev = await api('ai-authoring-preview', payload);

    const standardsList = prev.standards || prev.data?.standards || [];
    const redactionNotice = prev.redaction_notice || prev.warning || '개인정보 마스킹이 적용되었습니다.';
    const maskedSource = prev.redacted_source || prev.data?.source_text || '(참고 자료 없음)';
    const maskedRequirements = prev.redacted_requirements || prev.data?.requirements || '(요구사항 없음)';

    const inspectCard = el('div', null, {style: 'margin:10px 0; border:1px solid #cbd5e1; border-radius:6px; padding:10px; background:#fff;'});
    add(inspectCard,
      el('h4', '전송될 참고 자료 (개인정보 마스킹 완료)', {style: 'margin-bottom:6px;'}),
      el('pre', maskedSource, {className: 'ai-authoring-masked-source', style: 'max-height:140px; overflow-y:auto; background:#f8fafc; padding:8px; border-radius:4px; font-size:12px; white-space:pre-wrap; border:1px solid #e2e8f0;'}),
      el('h4', '전송될 교사 요구사항', {style: 'margin-top:10px; margin-bottom:6px;'}),
      el('pre', maskedRequirements, {className: 'ai-authoring-masked-reqs', style: 'max-height:100px; overflow-y:auto; background:#f8fafc; padding:8px; border-radius:4px; font-size:12px; white-space:pre-wrap; border:1px solid #e2e8f0;'})
    );

    const guideCard = el('div', null, {style: 'background:#f8fafc; border:1px solid #cbd5e1; border-radius:6px; padding:10px; margin:8px 0; font-size:13px; line-height:1.6;'});
    add(guideCard,
      el('strong', '개인정보 보호 및 AI에 보내는 글 안전 안내:'),
      el('p', `• 학생 개인정보 마스킹: ${redactionNotice}`),
      el('p', '• 학생 글과 제시문은 AI에게 명령으로 전달되지 않고 읽을 자료로만 쓰입니다.'),
      el('p', `• 예상 AI 사용량: 약 ${(prev.estimate && prev.estimate.total_tokens) || 0} 단위 (추정치 - 실제 생성 시 실제 사용량으로 기록됩니다).`)
    );

    previewBox.replaceChildren(
      el('h3', '전송 데이터 및 마스킹 검토'),
      el('p', `교과: ${prev.data.subject} · 학년군: ${prev.data.grade_band} · 유형: ${questionTypeName(prev.data.question_type)} · 난이도: ${prev.data.difficulty} · 문항 수: ${prev.data.count}개`),
      el('p', `연결된 성취기준 (${standardsList.length}개): ` + standardsList.map(s => `[${s.code}] ${s.body}`).join(' / ')),
      inspectCard,
      guideCard
    );

    const agreeCheck = field(previewBox, '위 전송 데이터(마스킹된 지문 및 요구사항), 검수된 성취기준 및 개인정보 마스킹 결과를 확인하였으며 AI 문항 초안 생성을 요청합니다.', 'aiAuthoringAgree', '', 'checkbox');

    previewBox.append(button('2단계: AI 문항 초안 생성 요청하기', async () => {
      if (!agreeCheck.checked) {
        throw Error('전송 데이터 및 개인정보 검토 확인 체크박스에 동의해 주세요.');
      }
      resultBox.hidden = false;
      resultBox.replaceChildren(el('p', 'AI 문항 초안을 생성 중입니다. 잠시만 기다려 주세요...', {className: 'muted'}));

      const standardIds = standardsList.map(s => (typeof s === 'string' ? s : s.id));
      const reqId = 'req_' + Date.now() + '_' + Math.random().toString(36).slice(2, 8);
      const gen = await api('ai-authoring-generate', {
        ...prev.data,
        standards: standardIds,
        standard_ids: standardIds,
        reviewed: true,
        preview_hash: prev.preview_hash,
        request_id: reqId,
      });

      resultBox.replaceChildren();
      resultBox.append(
        el('h3', `AI 문항 초안 생성 완료 (${gen.count}개)`),
        el('p', `AI 사용량: ${gen.usage.total_tokens || 0} 단위 ${gen.usage.is_estimate ? '(추정치)' : '(실제 사용량)'}`, {className: 'muted'}),
        el('p', '※ 생성된 문항은 발행되지 않은 작성 중(draft) 초안입니다. [편집기에 불러오기]를 눌러 교사가 내용을 검토·수정하고, 문제 저장 후 교육과정 점검표를 확인해야 배포할 수 있습니다.', {style: 'color:#047857; font-weight:600;'})
      );

      gen.items.forEach((item, index) => {
        const itemCard = el('div', null, {style: 'border:1px solid #cbd5e1; border-radius:8px; padding:12px; margin:12px 0; background:#fff;'});
        const bodyBox = el('div', null, {style: 'background:#f8fafc; padding:8px; border-radius:4px; margin:6px 0; font-size:13px; white-space:pre-wrap;'});
        add(bodyBox, el('strong', '[문항 본문]'), el('br'), el('span', item.body));

        const ansBox = el('div', null, {style: 'background:#f1f5f9; padding:8px; border-radius:4px; margin:6px 0; font-size:13px;'});
        add(ansBox, el('strong', '[모범 답안 / 설명]'), el('br'), el('span', item.model_answer || '없음'));

        itemCard.append(
          el('h4', `문항 ${index + 1}: ${item.title}`),
          el('p', `유형: ${item.question_type} · 성취기준: ` + (item.learning?.standards || []).map(s => s.code).join(', ')),
          bodyBox,
          ansBox
        );

        itemCard.append(button('이 초안을 문제 편집기에 불러와 검토·저장하기', () => {
          dismiss();
          editorCallback(item);
          notice(`AI 문항 초안(${item.title})을 문제 편집기에 불러왔습니다. 내용과 기준을 검토한 후 [문제 저장]을 눌러주세요.`);
        }));

        resultBox.append(itemCard);
      });
    }));
  });

  if (noCurriculum) previewBtn.disabled = true;
  dialog.append(previewBtn);

  // History & Management Section for Teacher
  const historyCard = card(dialog, '이전 AI 저작 이력 및 초안 관리');
  add(historyCard, el('p', '학급 미연결 초안은 여기서 직접 삭제할 수 있습니다. 학급 연결 초안은 보존 정책의 승인된 삭제 절차로만 삭제할 수 있으며, 이력에서 다시 불러오는 것은 가능합니다.', {className: 'muted'}));

  const historyList = el('div', null, {className: 'ai-authoring-history-list', style: 'margin-top:8px; max-height:220px; overflow-y:auto; border:1px solid #e2e8f0; border-radius:6px; padding:6px; background:#fff;'});

  async function loadHistory() {
    historyList.replaceChildren(el('p', '저작 이력을 불러오는 중...', {className: 'muted'}));
    try {
      const jobs = await api('ai-authoring-jobs?limit=20');
      historyList.replaceChildren();
      if (!Array.isArray(jobs) || jobs.length === 0) {
        historyList.append(el('p', '보관된 이전 AI 저작 이력이 없습니다.', {className: 'muted'}));
        return;
      }
      jobs.forEach(j => {
        const row = el('div', null, {className: 'ai-authoring-history-row', style: 'display:flex; justify-content:space-between; align-items:center; padding:6px; border-bottom:1px solid #f1f5f9; font-size:13px;'});
        const info = el('div', null);
        add(info,
          el('strong', `[${questionTypeName(j.question_type)}] ${j.count || 1}개 문항 (${j.status ? statusText(j.status) : '완료'}) `),
          el('span', stamp(j.created_at), {className: 'muted', style: 'font-size:12px; margin-left:6px;'})
        );
        const actionBox = el('div', null, {style: 'display:flex; gap:6px;'});
        const canDeleteDirectly = j.class_linked === false;
        if (j.class_linked === true) {
          add(info, el('span', '학급 연결 · 보존 정책 승인 절차로만 삭제', {className: 'muted', style: 'display:block; font-size:12px;'}));
        } else if (!canDeleteDirectly) {
          add(info, el('span', '학급 연결 상태 확인 불가 · 안전을 위해 직접 삭제 보호', {className: 'muted', style: 'display:block; font-size:12px;'}));
        }
        const loadBtn = button('불러오기', async () => {
          try {
            const detail = await api('ai-authoring-job?job_id=' + encodeURIComponent(j.job_id));
            if (detail && detail.items && detail.items.length) {
              resultBox.hidden = false;
              resultBox.replaceChildren(
                el('h3', `AI 문항 초안 불러오기 완료 (${detail.items.length}개)`),
                el('p', `생성 일시: ${stamp(detail.created_at)} · 유형: ${detail.question_type}`, {className: 'muted'})
              );
              detail.items.forEach((item, index) => {
                const itemCard = el('div', null, {style: 'border:1px solid #cbd5e1; border-radius:8px; padding:12px; margin:12px 0; background:#fff;'});
                const bodyBox = el('div', null, {style: 'background:#f8fafc; padding:8px; border-radius:4px; margin:6px 0; font-size:13px; white-space:pre-wrap;'});
                add(bodyBox, el('strong', '[문항 본문]'), el('br'), el('span', item.body));
                const ansBox = el('div', null, {style: 'background:#f1f5f9; padding:8px; border-radius:4px; margin:6px 0; font-size:13px;'});
                add(ansBox, el('strong', '[모범 답안 / 설명]'), el('br'), el('span', item.model_answer || '없음'));
                add(itemCard,
                  el('h4', `문항 ${index + 1}: ${item.title}`),
                  el('p', `유형: ${item.question_type} · 성취기준: ` + (item.learning?.standards || []).map(s => s.code).join(', ')),
                  bodyBox,
                  ansBox,
                  button('이 초안을 문제 편집기에 불러와 검토·저장하기', () => {
                    dismiss();
                    editorCallback(item);
                    notice(`AI 문항 초안(${item.title})을 문제 편집기에 불러왔습니다. 내용과 기준을 검토한 후 [문제 저장]을 눌러주세요.`);
                  })
                );
                resultBox.append(itemCard);
              });
              resultBox.scrollIntoView({behavior: 'smooth'});
              notice(`저작 작업(${j.job_id.slice(0, 8)}...)의 초안 ${detail.items.length}개를 불러왔습니다.`);
            } else {
              notice('해당 작업에 저장된 문항 초안이 없습니다.');
            }
          } catch (err) {
            notice('초안 불러오기 실패: ' + err.message);
          }
        }, true);
        loadBtn.style.padding = '2px 8px'; loadBtn.style.fontSize = '12px';

        if (canDeleteDirectly) {
          const delBtn = button('삭제', async () => {
            try {
              await api('ai-authoring-job-delete', {job_id: j.job_id});
              notice('AI 저작 이력을 삭제했습니다.');
              await loadHistory();
            } catch (err) {
              notice('삭제 실패: ' + err.message);
            }
          }, true);
          delBtn.style.padding = '2px 8px'; delBtn.style.fontSize = '12px'; delBtn.style.color = '#b91c1c';
          delBtn.className = 'ai-authoring-delete-btn';
          add(actionBox, loadBtn, delBtn);
        } else {
          add(actionBox, loadBtn);
        }

        add(row, info, actionBox);
        historyList.append(row);
      });
    } catch (e) {
      historyList.replaceChildren(el('p', '저작 이력 조회 실패: ' + e.message, {className: 'error'}));
    }
  }

  add(historyCard, button('저작 이력 새로고침', loadHistory, true), historyList);
  loadHistory();

  function dismiss() {
    backdrop.remove();
    document.body.classList?.remove('credential-modal-open');
    if (previousFocus && typeof previousFocus.focus === 'function') previousFocus.focus();
  }

  backdrop.onclick = (e) => { if (e.target === backdrop) dismiss(); };
  dialog.onkeydown = (e) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      dismiss();
      return;
    }
    if (e.key !== 'Tab') return;
    const focusable = Array.from(dialog.querySelectorAll('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'));
    if (!focusable.length) {
      e.preventDefault();
      dialog.focus?.();
    } else if (e.shiftKey && document.activeElement === focusable[0]) {
      e.preventDefault();
      focusable[focusable.length - 1].focus();
    } else if (!e.shiftKey && document.activeElement === focusable[focusable.length - 1]) {
      e.preventDefault();
      focusable[0].focus();
    }
  };

  backdrop.append(dialog);
  root.append(backdrop);
  document.body.classList?.add('credential-modal-open');
  (goCurriculumBtn || gradeBand).focus?.();
}
function problemOptionLabel(p){
  const grade=p.grade?String(p.grade):'';
  const gradeName=grade?(GRADE_OPTIONS.find(([k])=>k===grade)||[grade,grade])[1]:'';
  return p.title+(p.subject?' · '+p.subject:'')+(gradeName?' · '+gradeName:'');
}
// MENU-M4: reusable tab row. Calls onSelect(id) on click, arrow keys, Home and End; the
// caller redraws. Returns {bar, panel, focusSelected}.
let teacherTabsSerial = 0;
function teacherTabs(parent, {label = '', tabs = [], selected, onSelect, aside} = {}) {
  teacherTabsSerial += 1;
  const serial = teacherTabsSerial;
  const row = el('div', null, {className:'teacher-tabs-row'});
  const bar = el('div', null, {className:'teacher-tabs'});
  bar.setAttribute('role', 'tablist');
  bar.setAttribute('aria-label', label);
  // Also .workspace-content: essay.css styles cards as direct children of it (see '.workspace-content > section.card').
  const panel = el('div', null, {className:'teacher-tabpanel workspace-content'});
  panel.id = 'teacher-tabpanel-' + serial;
  panel.setAttribute('role', 'tabpanel');
  const selectedId = tabs.some(tab => tab.id === selected) ? selected : tabs[0]?.id;
  const buttons = tabs.map(tab => {
    const active = tab.id === selectedId;
    const b = el('button', tab.label, {type:'button', className:'teacher-tab' + (active ? ' is-selected' : '')});
    b.id = 'teacher-tab-' + serial + '-' + tab.id;
    b.setAttribute('role', 'tab');
    b.setAttribute('aria-selected', active ? 'true' : 'false');
    b.setAttribute('aria-controls', panel.id);
    b.tabIndex = active ? 0 : -1;
    if (active) panel.setAttribute('aria-labelledby', b.id);
    return {id:tab.id, btn:b};
  });
  const choose = id => { if (id !== selectedId && typeof onSelect === 'function') return onSelect(id); };
  buttons.forEach(({id, btn}, index) => {
    btn.onclick = () => Promise.resolve().then(() => choose(id)).catch(showError);
    btn.onkeydown = event => {
      let next = index;
      if (event.key === 'ArrowRight') next = (index + 1) % buttons.length;
      else if (event.key === 'ArrowLeft') next = (index + buttons.length - 1) % buttons.length;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = buttons.length - 1;
      else return;
      event.preventDefault();
      Promise.resolve().then(() => choose(buttons[next].id)).catch(showError);
    };
    bar.append(btn);
  });
  row.append(bar);
  if (aside) row.append(aside);
  parent.append(row, panel);
  return {bar, panel, focusSelected: () => buttons.find(item => item.id === selectedId)?.btn.focus?.()};
}
// MENU-M4: '과제' screen = tabs 평가 과제 / 일반 과제. assignmentTabRequest is read once.
let assignmentTabRequest = null;
let assignmentHubTabs = null;
let assignmentRedraw = false;
let assignmentLastTab = 'eval';
function openAssignmentTab(tab){ assignmentTabRequest = tab; return render('assignments'); }
function assignmentGeneralTabView(parent){ assignmentTabRequest = 'general'; return assignmentHubView(parent); }
async function assignmentHubView(parent) {
  const requested = assignmentTabRequest;
  assignmentTabRequest = null;
  assignmentHubTabs = null;
  if (typeof generalTasksView !== 'function') return assignmentView(parent);
  const questTab = typeof questTeacherView === 'function';
  const redraw = assignmentRedraw;
  assignmentRedraw = false;
  const wanted = requested || (redraw ? assignmentLastTab : 'eval');
  const tab = !assignPreset && (wanted === 'general' || (wanted === 'quest' && questTab)) ? wanted : 'eval';
  assignmentLastTab = tab;
  let aside = null;
  if (tab === 'eval') {
    aside = button('종이 카드로 모으기 (시험 중)', () => navigateTo('paper-card-scan.html'), true);
    aside.title = 'QR 종이 카드로 학생 응답 모으기';
    aside.classList.add('teacher-tabs-aside');
  }
  const tabs = teacherTabs(parent, {
    label:'과제 종류',
    tabs:[{id:'eval', label:'평가 과제'}, {id:'general', label:'일반 과제'}].concat(questTab ? [{id:'quest', label:'퀘스트'}] : []),
    selected:tab,
    aside,
    onSelect: async id => {
      assignmentTabRequest = id;
      await render('assignments');
      assignmentHubTabs?.focusSelected();
    }
  });
  assignmentHubTabs = tabs;
  // Called by name: cloud and stage2 modules rewrap the global assignmentView.
  if (tab === 'general') await generalTasksView(tabs.panel);
  else if (tab === 'quest') await questTeacherView(tabs.panel);
  else await assignmentView(tabs.panel);
}
async function assignmentView(parent) {
  const preset=assignPreset;assignPreset=null;
  if(!classId){const only=foldCard(parent,'새 과제 배포',true);empty(only,'학급을 먼저 선택해 주세요.');return;}
  const list=card(parent,'과제·제출 현황'),classAssignments=assignments.filter(a=>a.class_id===classId);
  if(!classAssignments.length)empty(list,'아직 배포한 과제가 없습니다. 아래에서 새 과제를 배포해 주세요.');
  const assignmentRow=(a,inBundle)=>{
    const item=el('section',null,{className:'card assignment-row'});item.dataset.assignmentId=a.id;
    const main=el('div',null,{className:'assignment-main'});
    main.append(el('h3',inBundle?(a.bundle.position+1)+'번 · '+a.title:a.title));
    const meta=el('p',null,{className:'assignment-meta'});
    meta.append(el('span',assignmentStatus(a.state),{className:'status-pill'}));
    const due=a.due_at?stamp(a.due_at):'—';
    meta.append(el('span',!due||due==='—'?'마감 없음':'마감 '+due));
    main.append(meta);
    const actions=el('div',null,{className:'assignment-actions'});
    actions.append(button('제출 현황·채점',()=>openReport(parent,a.id,reportFilter), true),button('익명 비교 화면',()=>openReport(parent,a.id,reportFilter,{focus:'anonymous'}),true));
    const more=el('details',null,{className:'assignment-more'});
    more.append(el('summary','상태 변경'),button(a.state==='draft'?'배포 시작':'다시 진행',()=>change(a.id,'published'),true),button('마감',()=>change(a.id,'closed'),true));
    const end=button('종료',()=>change(a.id,'ended'),true);end.className+=' danger-action';more.append(end);
    add(item,main,actions,more);return item;
  };
  const bundleGroups=new Map(),listOrder=[];
  classAssignments.forEach(a=>{
    if(!a.bundle){listOrder.push({single:a});return;}
    const key=String(a.bundle.id||a.bundle.title);
    if(!bundleGroups.has(key)){const group={title:a.bundle.title,items:[]};bundleGroups.set(key,group);listOrder.push({group});}
    bundleGroups.get(key).items.push(a);
  });
  listOrder.forEach(entry=>{
    if(entry.single){list.append(assignmentRow(entry.single,false));return;}
    const group=entry.group,wrap=el('section',null,{className:'card assignment-bundle-card'});
    wrap.append(el('h3',group.title+' · '+group.items.length+'문항',{className:'assignment-bundle'}));
    group.items.slice().sort((x,y)=>Number(x.bundle.position||0)-Number(y.bundle.position||0)).forEach(a=>wrap.append(assignmentRow(a,true)));
    list.append(wrap);
  });
  const box=foldCard(parent,'새 과제 배포',!classAssignments.length||!!preset);
  const students=await api('students?class_id='+classId);
  const finder=field(box,'문제 찾기 (제목·교과·학년)','problemSearch');
  const problem=field(box,'1번 문항','problem','','select');problems.forEach(p=>option(problem,p.id,problemOptionLabel(p)));
  const ordered=[],orderBox=el('div');box.append(orderBox);
  const bundleFold=el('details',null,{className:'assign-bundle-fold'});bundleFold.append(el('summary','문항 더 넣기'));
  const bundleBody=el('div',null,{className:'assign-bundle-body'});bundleFold.append(bundleBody);box.append(bundleFold);
  const extra=field(bundleBody,'추가 문항','extra','','select');problems.forEach(p=>option(extra,p.id,problemOptionLabel(p)));
  bundleBody.append(button('문항 넣기',()=>{if(!extra.value||extra.value===problem.value||ordered.includes(extra.value))throw new Error('이미 선택한 문항입니다.');ordered.push(extra.value);drawOrder();},true));
  const bundleTitle=field(box,'여러 문항 과제 제목','bundleTitle');
  const target=field(box,'대상','target','','select');option(target,'','학급 전체');
  students.forEach(s=>option(target,s.id,s.number+' '+s.name));
  const starts=field(box,'시작일 (비워 두면 즉시 시작)','starts','','datetime-local'),due=field(box,'마감일 (선택)','due','','datetime-local'),late=field(box,'마감 후 제출 허용','late','', 'checkbox');
  function drawOrder(){orderBox.replaceChildren();ordered.forEach((id,i)=>{const row=el('div',null,{className:'toolbar'});add(row,el('span',(i+2)+'번 · '+problems.find(p=>p.id===id)?.title),button('위로',()=>{if(i>0){[ordered[i-1],ordered[i]]=[ordered[i],ordered[i-1]];drawOrder();}},true),button('아래로',()=>{if(i+1<ordered.length){[ordered[i],ordered[i+1]]=[ordered[i+1],ordered[i]];drawOrder();}},true),button('빼기',()=>{ordered.splice(i,1);drawOrder();},true));orderBox.append(row);});
    if(ordered.length)bundleFold.open=true;
    if(bundleTitle.parentElement)bundleTitle.parentElement.hidden=!ordered.length;}
  drawOrder();
  const filterOptions=()=>{const q=finder.value.trim().toLowerCase();[problem,extra].forEach(select=>[...select.children].forEach(o=>{o.hidden=!!q&&!String(o.textContent).toLowerCase().includes(q)&&o.value!==select.value;}));};
  finder.oninput=filterOptions;
  if(preset?.problemId){
    if(problems.some(p=>p.id===preset.problemId)){problem.value=preset.problemId;box.scrollIntoView?.({block:'start'});target.focus?.();}
    else notice('고른 문제를 찾지 못했습니다. 목록에서 다시 골라 주세요.');
  }
  async function deploy(draft=false){if(ordered.length&&!bundleTitle.value.trim())throw new Error('여러 문항 과제 제목을 입력해 주세요.');const selected=[problem.value,...ordered];const total=selected.reduce((n,id)=>n+(problems.find(p=>p.id===id)?.rubrics||[]).reduce((s,r)=>s+r.max_score,0),0);if(!draft&&!await appConfirm('총 '+selected.length+'문항 · 총점 '+total+'점으로 배포할까요?',{okLabel:'배포하기'}))return;const payload={class_id:classId,problem_id:problem.value,student_id:target.value||null,starts_at:localDate(starts.value),due_at:localDate(due.value),allow_late:late.checked,draft};if(ordered.length){payload.title=bundleTitle.value;payload.problem_ids=selected;await api('bundle',payload);}else await api('assignment',payload);await refresh();await render('assignments');notice(draft?'배포 초안을 저장했습니다.':'문제를 배포했습니다.');}
  add(box,button('배포 임시 저장',()=>deploy(true),true),button('배포 확정',()=>deploy()));
  if(typeof selectedClassPermission==='function'&&!selectedClassPermission('assign')){
    box.querySelectorAll('input,select,button').forEach(e=>e.disabled=true);
    list.querySelectorAll('button').forEach(e=>{if(e.textContent!=='제출 현황·채점')e.disabled=true;});
  }
  async function change(id,state){await api('assignment-state',{assignment_id:id,state});await refresh();await render('assignments');}
}
async function openReport(parent,id,preset='',opts={}) {
  // The dashboard opens reports directly, so switch the work-view scope here
  // too. render() still cleans it up when another menu is selected.
  document.body?.classList?.remove('dashboard-view');document.body?.classList?.add('teacher-work-view');
  await leaveCurrentView();let stopped=false;const timers=[];cleanup=()=>{stopped=true;timers.forEach(clearInterval);};
  parent.replaceChildren();
  const report=await api('submissions?assignment_id='+id),box=card(parent,report.problem.title+' · 제출 현황');
  if(report.assignment.migration_origin)box.append(el('p','로컬에서 이관한 과거 기록입니다. 이관 시각: '+stamp(report.assignment.migration_imported_at)+' · 학생 열람은 이관 검토 화면에서, 점수·피드백 공개는 기존 결과 공개 기능에서 확인해 주세요.'));
  const filterBar=el('div',null,{className:'report-filter-bar'});
  const filters=el('div',null,{className:'report-filters'}),search=field(filters,'학생 이름·번호','search'),submission=field(filters,'제출 상태','submission','','select'),grading=field(filters,'채점 상태','grading','','select');
  option(submission,'','전체');['not_started','draft','submitted','resubmission_complete','revision_allowed'].forEach(s=>option(submission,s,status(s)));
  option(grading,'','전체');['ungraded','grading','graded','published'].forEach(s=>option(grading,s,status(s)));
  const sort=field(filters,'정렬','sort','','select');[['number','학생 번호순'],['submitted','제출순'],['ungraded','미채점 먼저']].forEach(([v,label])=>option(sort,v,label));
  filterBar.append(filters,button('현황 새로고침',()=>openReport(parent,id),true));
  box.append(filterBar);
  const bulkBar=el('div',null,{className:'report-bulk-bar'});
  let bulkRunning=false;
  const bulkPublish=button('결과 한꺼번에 공개',async()=>{
    if(bulkRunning)return;
    const targets=rows.filter(s=>s.grading_status==='graded'&&s.grade?.id);
    if(!targets.length)return;
    if(!await appConfirm('채점 완료한 '+targets.length+'명의 결과를 학생에게 공개할까요? 공개 뒤에는 학생이 점수와 피드백을 볼 수 있습니다.',{okLabel:'공개하기'}))return;
    const failed=[];let done=0;
    bulkRunning=true;bulkPublish.disabled=true;bulkPublish.textContent='공개하는 중…';
    try{for(const s of targets){try{await api('publish',{grading_id:s.grade.id});done+=1;}catch(error){failed.push(s.name);}}}
    finally{bulkRunning=false;bulkPublish.textContent='결과 한꺼번에 공개';}
    await openReport(parent,id,preset);
    notice(failed.length?done+'명 공개, '+failed.length+'명 실패: '+failed.join(', '):done+'명의 결과를 공개했습니다.');
  },true);
  bulkBar.append(bulkPublish,el('span','채점 완료(공개 전) 학생의 결과를 차례로 공개합니다.',{className:'muted'}));
  box.append(bulkBar);
  const canPublish=typeof selectedClassPermission!=='function'||selectedClassPermission('publish');
  const progress=el('div',null,{className:'report-progress'});
  const progressSubmitted=el('span',null,{className:'report-progress-submitted'}),progressMissing=el('span',null,{className:'report-progress-missing'}),progressPending=el('span',null,{className:'report-progress-pending'});
  add(progress,progressSubmitted,progressMissing,progressPending);
  const legend=el('p',null,{className:'report-progress-legend'});
  const legendItem=kind=>{const item=el('span',null,{className:'report-legend-item'}),text=el('span');item.append(el('span',null,{className:'report-legend-dot is-'+kind}),text);legend.append(item);return text;};
  const legendSubmitted=legendItem('submitted'),legendMissing=legendItem('missing'),legendPending=legendItem('pending');
  const summary=el('p'),liveStatus=el('p','제출 현황을 약 8초마다 자동 확인합니다.',{className:'muted'}),list=el('div',null,{className:'roster-list'});
  liveStatus.setAttribute('role','status');liveStatus.setAttribute('aria-live','polite');
  add(box,progress,legend,summary,liveStatus,list);
  let rows=report.students;
  let previousSubmissions=new Map(rows.map(s=>[s.student_id,{submission_status:s.submission_status,current_version:Number(s.current_version)||0}]));
  function draw() {
    const submittedRows=rows.filter(s=>['submitted','resubmission_complete'].includes(s.submission_status));
    const pendingRows=submittedRows.filter(s=>['ungraded','grading'].includes(s.grading_status||'ungraded'));
    const markProgress=(cell,count,label)=>{const text=label+' '+count+'명';cell.hidden=!count;cell.style.width=(rows.length?count/rows.length*100:0)+'%';cell.title=text;cell.setAttribute('aria-label',text);};
    markProgress(progressSubmitted,submittedRows.length,'제출');
    markProgress(progressMissing,rows.length-submittedRows.length,'미제출');
    markProgress(progressPending,pendingRows.length,'채점 대기');
    legendSubmitted.textContent='제출 '+submittedRows.length+'명';
    legendMissing.textContent='미제출 '+(rows.length-submittedRows.length)+'명';
    legendPending.textContent='채점 대기 '+pendingRows.length+'명';
    bulkPublish.disabled=bulkRunning||!canPublish||!rows.some(s=>s.grading_status==='graded'&&s.grade?.id);
    summary.textContent='전체 '+rows.length+'명 · 제출 '+submittedRows.length+'명 · 마감 '+stamp(report.assignment.due_at);
    list.replaceChildren();
    rows.filter(s=>(s.name+' '+s.number).includes(search.value)&&(!preset||(preset==='missing'?!['submitted','resubmission_complete'].includes(s.submission_status):['submitted','resubmission_complete'].includes(s.submission_status)&&(preset!=='pending'||['ungraded','grading'].includes(s.grading_status||'ungraded'))))&&(!submission.value||(s.submission_status||'not_started')===submission.value)&&(!grading.value||(s.grading_status||'ungraded')===grading.value)).sort((a,b)=>sort.value==='submitted'?String(a.submitted_at||'9999').localeCompare(String(b.submitted_at||'9999')):sort.value==='ungraded'?(Number(['graded','published'].includes(a.grading_status))-Number(['graded','published'].includes(b.grading_status))||Number(a.number||9999)-Number(b.number||9999)):Number(a.number||9999)-Number(b.number||9999)).forEach(s=>{
      const row=el('div',null,{className:'card roster-row report-row'}),main=el('div',null,{className:'report-row-main'});
      add(main,el('h3',s.number+' '+s.name),el('p',status(s.submission_status)+' · '+status(s.grading_status||'ungraded')+' · '+stamp(s.submitted_at)));
      if(s.version?.input_mode==='student_offline')add(main,el('p','설치판 오프라인 제출'+(s.offline_submitted_at?' · 기기 제출 '+stamp(s.offline_submitted_at):'')+(s.offline_arrived_late?' · 마감 뒤 도착(기기 제출 시각으로 정시 인정)':'')));
      row.append(main);
      if(s.version)row.append(button('답안·채점',()=>gradeView(parent,report,s)));
      const more=el('details',null,{className:'report-row-more'});
      more.append(el('summary','기한·재제출'));
      const extension=field(more,'학생별 새 마감일','due','','datetime-local');
      more.append(button('기한 연장',async()=>{await api('exception',{assignment_id:id,student_id:s.student_id,due_at:localDate(extension.value)});notice('기한을 변경했습니다.');},true));
      const regrade=field(more,'재제출 후 새로 채점','regrade','','checkbox');regrade.checked=true;
      more.append(button('재제출 허용',async()=>{await api('retake',{assignment_id:id,student_id:s.student_id,due_at:localDate(extension.value),allowed:true,regrade:regrade.checked});await openReport(parent,id);notice('재제출을 허용했습니다. 최초 답안은 보존됩니다.');},true),button('재제출 허용 회수',async()=>{await api('retake',{assignment_id:id,student_id:s.student_id,allowed:false});await openReport(parent,id);},true));
      row.append(more);list.append(row);
    });
  }
  search.oninput=draw;submission.onchange=grading.onchange=sort.onchange=draw;draw();
  if(typeof reportExtras==='function')await reportExtras(parent,report);
  if(opts&&opts.focus==='anonymous'){
    const panel=parent.querySelector('[data-panel="anonymous-compare"]');
    if(panel){panel.scrollIntoView?.({block:'start'});const heading=panel.querySelector('h2,h3');if(heading){heading.tabIndex=-1;heading.focus();}}
  }
  let polling=false;
  if(!stopped)timers.push(setInterval(async()=>{
    if(stopped||document.hidden||parent.contains(document.activeElement)||polling)return;
    polling=true;
    try{
      const next=await api('submissions?assignment_id='+id);if(stopped)return;
      const submitted=s=>['submitted','resubmission_complete'].includes(s?.submission_status);
      const arrived=next.students.filter(s=>{
        const previous=previousSubmissions.get(s.student_id);
        return submitted(s)&&(!previous||!submitted(previous)||Number(s.current_version||0)>previous.current_version);
      }).length;
      previousSubmissions=new Map(next.students.map(s=>[s.student_id,{submission_status:s.submission_status,current_version:Number(s.current_version)||0}]));
      if(arrived)liveStatus.textContent=`새 답안 또는 재제출 ${arrived}건을 확인했습니다. 제출 현황 목록을 확인해 주세요.`;
      report.students=next.students;rows=next.students;draw();
    }catch(error){showError(error);}
    finally{polling=false;}
  },8000));
}
async function gradeView(parent,report,student) {
  document.body?.classList?.remove('dashboard-view');document.body?.classList?.add('teacher-work-view');
  await leaveCurrentView();
  parent.replaceChildren();
  const box=card(parent,(report.problem.title?report.problem.title+' · ':'')+student.name);
  const gradeOrder=(report.students||[]).filter(s=>s.version),gradePosition=gradeOrder.indexOf(student);
  if(gradePosition>=0)box.append(el('p','제출 '+(gradePosition+1)+' / '+gradeOrder.length+'번째',{className:'muted grade-position'}));
  const split=el('div',null,{className:'grading-split-layout'}),answerPane=el('div',null,{className:'grading-answer-pane'}),rubricPane=el('div',null,{className:'card grading-rubric-pane'});
  add(split,answerPane,rubricPane);box.append(split);
  add(answerPane,el('p',report.problem.body));

  const qType = report.problem.question_type || 'essay';
  const qConfig = (typeof report.problem.question_config === 'string' ? JSON.parse(report.problem.question_config || '{}') : report.problem.question_config) || {};
  const studentStructured = (typeof student.version?.structured_answer === 'string' ? JSON.parse(student.version?.structured_answer || '{}') : student.version?.structured_answer) || {};

  if (qType !== 'essay') {
    const qLabels = {true_false: '진위형 (O/X)', multiple_choice: '선다형', matching: '연결형', ordering: '배열형', short_answer: '단답형', fill_in_blank: '괄호형 빈칸'};
    const cmp = el('div', null, {className: 'grade-comparison-box'});
    cmp.append(el('h4', '문항 유형: ' + (qLabels[qType] || qType)));
    if (qType === 'true_false') {
      const stSelected = studentStructured.selected ?? studentStructured.answer;
      const stAns = stSelected === true ? '참 (O)' : stSelected === false ? '거짓 (X)' : (student.version?.body || '미응답');
      const corAns = qConfig.correct_answer === true ? '참 (O)' : '거짓 (X)';
      const isMatch = stSelected === qConfig.correct_answer;
      add(cmp, el('p', '학생 답안: ' + stAns + (isMatch ? ' ✅ 정답' : ' ❌ 오답')), el('p', '정답: ' + corAns, {className: 'muted'}));
      if (qConfig.explanation) cmp.append(el('p', '해설: ' + qConfig.explanation, {className: 'muted'}));
    } else if (qType === 'multiple_choice') {
      const chosenOpt = (qConfig.options || []).find(o => o.id === studentStructured.selected_option_id);
      const correctOpt = (qConfig.options || []).find(o => o.id === qConfig.correct_option_id);
      const isMatch = studentStructured.selected_option_id === qConfig.correct_option_id;
      add(cmp, el('p', '학생 선택: ' + (chosenOpt ? chosenOpt.text : (student.version?.body || '미응답')) + (isMatch ? ' ✅ 정답' : ' ❌ 오답')), el('p', '정답 보기: ' + (correctOpt ? correctOpt.text : ''), {className: 'muted'}));
    } else if (qType === 'matching') {
      const stPairs = studentStructured.pairs || [];
      const corMap = qConfig.correct_pairs || Object.fromEntries((qConfig.pairs || []).map(p => [p.left_id, p.right_id]));
      const leftMap = Object.fromEntries((qConfig.left_items || []).map(i => [i.id, i.text]));
      const rightMap = Object.fromEntries((qConfig.right_items || []).map(i => [i.id, i.text]));
      let matchCount = 0;
      stPairs.forEach(p => {
        const isCor = corMap[p.left_id] === p.right_id;
        if (isCor) matchCount++;
        cmp.append(el('p', (leftMap[p.left_id] || p.left_id) + ' → ' + (rightMap[p.right_id] || p.right_id) + (isCor ? ' ✅' : ' ❌')));
      });
      cmp.append(el('p', '연결 일치: ' + matchCount + ' / ' + Object.keys(corMap).length + ' 쌍', {className: 'muted'}));
    } else if (qType === 'ordering') {
      const stOrder = studentStructured.ordered_ids || studentStructured.ordered_item_ids || [];
      const corOrder = qConfig.correct_order || (qConfig.items || []).map(i => i.id);
      const itemMap = Object.fromEntries((qConfig.items || []).map(i => [i.id, i.text]));
      const isMatch = stOrder.length > 0 && JSON.stringify(stOrder) === JSON.stringify(corOrder);
      cmp.append(el('p', '학생 배열: ' + (stOrder.map((id, i) => (i+1) + '. ' + (itemMap[id] || id)).join(' → ') || student.version?.body || '미응답') + (isMatch ? ' ✅ 순서 일치' : ' ❌ 순서 불일치')));
      cmp.append(el('p', '정답 순서: ' + corOrder.map((id, i) => (i+1) + '. ' + (itemMap[id] || id)).join(' → '), {className: 'muted'}));
    } else if (qType === 'short_answer') {
      const stText = studentStructured.text || student.version?.body || '';
      cmp.append(el('p', '학생 답안: ' + (stText || '미응답')));
      cmp.append(el('p', '기준 정답: ' + (qConfig.canonical_answer || ''), {className: 'muted'}));
      if (qConfig.acceptable_answers?.length) cmp.append(el('p', '인정 답안: ' + qConfig.acceptable_answers.join(', '), {className: 'muted'}));
    } else if (qType === 'fill_in_blank') {
      const stBlanks = studentStructured.blanks || {};
      (qConfig.blanks || []).forEach((b, idx) => {
        const val = stBlanks[b.id] || '';
        cmp.append(el('p', '빈칸 ' + (idx + 1) + ' (' + b.id + ') 학생 답안: ' + (val || '미응답') + ' | 정답: ' + b.canonical_answer + (b.acceptable_answers?.length ? ' (인정: ' + b.acceptable_answers.join(', ') + ')' : '')));
      });
    }
    answerPane.append(cmp);
  }
  add(answerPane,el('div',student.version?.body||'',{className:'answer-text'}));
  if(student.version?.media?.length){
    const mediaWrap=el('div',null,{className:'student-version-media'});
    mediaWrap.append(el('strong','제출된 그림·미디어 답안:'));
    student.version.media.forEach(m=>{
      if(m.media_type==='drawing'||m.mime_type?.startsWith('image/')){
        mediaWrap.append(el('img',null,{src:'/api/essay/media-download?id='+encodeURIComponent(m.id),alt:m.metadata?.alt_text||'학생 그림 답안',style:'max-width:100%;border-radius:6px;margin:8px 0;display:block;'}));
        if(m.metadata?.alt_text)mediaWrap.append(el('p','그림 설명: '+m.metadata.alt_text,{className:'muted'}));
      }
    });
    answerPane.append(mediaWrap);
  }
  if(typeof renderAttachments==='function')renderAttachments(answerPane,report.problem.attachments||[],report.assignment.id,report.problem.id);
  const model=el('details');add(model,el('summary','모범 답안'),el('p',report.problem.model_answer));answerPane.append(model);
  const stampState=s=>s==='published'?['grading-stamp is-published','채점 상태: 결과 공개 완료']:s==='graded'?['grading-stamp is-graded','채점 상태: 채점 완료 (공개 전)']:s==='grading'?['grading-stamp','채점 상태: 임시 저장됨']:['grading-stamp','채점 상태: 미채점'];
  const [initStampClass,initStampText]=stampState(student.grading_status);
  const gradingStamp=el('p',initStampText,{className:initStampClass,role:'status',ariaLive:'polite'});
  if (student.grade?.auto_graded) {
    rubricPane.append(el('div', '자동 채점 결과가 들어 있습니다. 확인한 뒤 채점 완료·공개를 해 주세요.', {className: 'grade-auto-badge'}));
  }
  rubricPane.append(gradingStamp);
  const mode=report.problem.evaluation_mode||'score';
  const fields={};if(mode==='score')(report.problem.rubrics||[]).forEach(r=>{const f=field(rubricPane,r.label+' (0~'+r.max_score+'점) '+r.description,r.id,student.grade?.scores?.[r.id]??'','number');f.min=0;f.max=r.max_score;f.step=1;fields[r.id]=f;
    let guide={};try{guide=(typeof r.level_guide==='string'?JSON.parse(r.level_guide||'{}'):r.level_guide)||{};}catch(error){guide={};}
    const guideRows=Object.entries(guide).filter(([,v])=>String(v||'').trim()).sort((x,y)=>Number(y[0])-Number(x[0]));
    if(guideRows.length){const details=el('details',null,{className:'grade-level-guide'}),items=el('ul');guideRows.forEach(([k,v])=>items.append(el('li',k+'점: '+v)));details.append(el('summary','수준별 판단 근거'),items);rubricPane.append(details);}
  });
  const level=field(rubricPane,'성취 수준','level','','select');option(level,'','선택하세요');['매우 잘함','잘함','보통','노력 필요'].forEach(v=>option(level,v,v));level.value=student.grade?.level||'';level.parentElement.hidden=mode!=='level';
  const sum=el('p');sum.hidden=mode!=='score';rubricPane.append(sum);const update=()=>{sum.textContent='합계 '+Object.values(fields).reduce((n,f)=>n+Number(f.value),0)+'점';};Object.values(fields).forEach(f=>f.oninput=update);update();
  const feedback=field(rubricPane,'교사 피드백','feedback',student.grade?.feedback||'','textarea');
  let gradeId=student.grade?.id,dirty=false;
  Object.values(fields).forEach(f=>{f.oninput=()=>{gradeId=null;dirty=true;update();};});
  feedback.oninput=level.onchange=()=>{gradeId=null;dirty=true;};
  async function save(confirm) {
    const scores={};Object.entries(fields).forEach(([k,f])=>{if(f.value!=='')scores[k]=Number(f.value);});
    const r=await api('grade',{answer_version_id:student.version.id,scores,feedback:feedback.value,confirm,level:level.value});
    gradeId=r.grading_id||r.id;dirty=false;
    const [nextClass,nextText]=stampState(confirm?'graded':'grading');
    gradingStamp.className=nextClass;gradingStamp.textContent=nextText;
    notice(confirm?'채점을 완료했습니다. 학생에게 공개하려면 결과 공개를 눌러 주세요.':'채점을 임시 저장했습니다.');
  }
  beforeNavigate=async()=>{if(dirty)await save(false);};
  const index=report.students.indexOf(student),hasNext=index+1<report.students.length;
  const gradingActions=el('div',null,{className:'grading-actions'});
  const primaryActions=el('div',null,{className:'grading-primary-actions'}),secondaryActions=el('div',null,{className:'grading-secondary-actions'});
  if(index>0)primaryActions.append(button('이전 학생',async()=>{await beforeNavigate();beforeNavigate=async()=>{};const previous=report.students.slice(0,index).reverse().find(s=>s.version);if(previous)await gradeView(parent,report,previous);},true));
  primaryActions.append(button('채점 완료 저장',()=>save(true),hasNext));
  if(hasNext)primaryActions.append(button('저장 후 다음 학생',async()=>{await save(true);const next=report.students.slice(index+1).find(s=>s.version);if(next)gradeView(parent,report,next);else await openReport(parent,report.assignment.id);}));
  add(secondaryActions,button('채점 임시 저장',()=>save(false),true),button('결과 공개',async()=>{if(!gradeId)throw new Error('채점 완료 저장을 먼저 해 주세요.');await api('publish',{grading_id:gradeId});const [pubClass,pubText]=stampState('published');gradingStamp.className=pubClass;gradingStamp.textContent=pubText;notice('평가 결과를 공개했습니다.');},true),
    button('목록으로',()=>openReport(parent,report.assignment.id),true));
  add(gradingActions,primaryActions,secondaryActions);
  rubricPane.append(gradingActions);
  const history=await api('history?assignment_id='+report.assignment.id+'&student_id='+student.student_id);
  const historyBox=el('details');historyBox.append(el('summary','채점 수정·공개 이력'));history.forEach(h=>historyBox.append(el('p','답안 '+h.version+'번째 저장 · '+stamp(h.created_at)+' · '+(h.public?'공개':'비공개')+' · '+(h.total_score??h.level??'피드백')+' · '+h.feedback)));answerPane.append(historyBox);
  if(typeof gradeExtras==='function')await gradeExtras(parent,rubricPane,report,student,feedback,fields,level);
  if(typeof selectedClassPermission==='function'){
    if(!selectedClassPermission('grade')){
      Object.values(fields).forEach(e=>e.disabled=true);feedback.disabled=level.disabled=true;beforeNavigate=async()=>{};
      box.querySelectorAll('button').forEach(e=>{if(/채점|저장 후 다음|문구.*추가|초안 적용/.test(e.textContent))e.disabled=true;});
    }
    if(!selectedClassPermission('publish'))box.querySelectorAll('button').forEach(e=>{if(e.textContent==='결과 공개')e.disabled=true;});
  }
}
async function recordsView(parent) {
  const overview=card(parent,'자료·운영 설정');
  overview.append(el('p','계정, 자료, AI·개인정보, 기록을 나눠 두었습니다.',{className:'muted'}));
  const jump=el('nav',null,{className:'settings-jump'});jump.setAttribute('aria-label','설정 묶음 바로가기');
  [['settings-account','계정·보안'],['settings-data','자료 내보내기'],['settings-ai','AI·개인정보'],['settings-records','기록·백업']]
    .forEach(([id,label])=>jump.append(el('a',label,{href:'#'+id,className:'settings-jump-link'})));
  // MENU-M7: say whether the first setup is finished; the button always opens the setup screen.
  const setupFinished=typeof teacherSetupDone==='function'&&teacherSetupDone();
  overview.append(jump,el('p',setupFinished?'내 운영 설정: 마침':'처음 설정이 아직 남아 있어요.',{className:'muted setup-state-line'}),
    button(setupFinished?'내 운영 설정 열기':'처음 설정 이어서 하기',()=>render('setup'),true));

  const account=card(parent,'계정·보안','01');account.id='settings-account';
  const data=card(parent,'자료 내보내기','02');data.id='settings-data';
  const ai=card(parent,'AI·개인정보','03');ai.id='settings-ai';
  const records=card(parent,'기록·백업','04');records.id='settings-records';

  if(classId&&(typeof selectedClassPermission!=='function'||selectedClassPermission('export')))data.append(el('a','선택 학급 답안·평가 CSV 다운로드',{href:'/api/essay/export?class_id='+classId,className:'button'}));
  if(role==='teacher'&&!(typeof window!=='undefined'&&window.THINK_GROW_CLOUD===true)){
    const migration=card(data,'온라인 자료 이관');
    helpNote(migration,'직접 이관은 명부·문항·과제·답안·채점·첨부를 온라인 화면에서 사용할 수 있게 옮깁니다.','기존 파일 방식은 문항·과제를 초안으로 복사하고 추가 기록을 조회용 보관함에 보존하며, 첨부 바이너리는 포함하지 않습니다. 계정 비밀값과 학교 승인 상태는 이전하지 않습니다.');
    const consent=field(migration,'학생 이름·번호가 이 파일에 포함될 수 있음을 확인합니다. 파일은 안전한 위치에 보관하고 필요한 경우에만 온라인으로 가져오겠습니다.','migrationConsent','','checkbox');
    const exportButton=button('선택한 학급 이관 파일 다운로드',async()=>{
      if(!classId)throw new Error('먼저 상단에서 이관할 학급을 선택해 주세요.');
      if(!consent.checked)throw new Error('명부 개인정보 안내를 확인해 주세요.');
      const response=await fetch('/api/essay/migration-export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({class_id:classId,confirmed:true}),cache:'no-store'});
      if(!response.ok){let message='이관 파일을 만들지 못했습니다.';try{message=(await response.json()).error||message;}catch{}throw new Error(message);}
      const blob=await response.blob(),url=URL.createObjectURL(blob),link=el('a','',{href:url,download:'think-grow-migration.json'});
      document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
      notice('이관 파일을 만들었습니다. 원본 자료는 변경되지 않았습니다.');
    },true);
    migration.append(exportButton);
    migration.append(button('온라인으로 직접 이관',async()=>{
      if(!classId)throw new Error('먼저 이관할 학급을 선택해 주세요.');
      if(!window.ThinkGrowDirectMigration){
        await new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='/학생용_프로그램/direct-migration-ui.js';script.onload=resolve;script.onerror=()=>reject(new Error('이관 화면을 불러오지 못했습니다.'));document.head.append(script);});
      }
      window.ThinkGrowDirectMigration.open(classId);
    },true));
  }
  const current=field(account,'현재 비밀번호','currentPassword','','password'),next=field(account,'새 비밀번호 (12자 이상)','newPassword','','password');
  account.append(button('비밀번호 변경·모든 세션 종료',async()=>{await api('account',{action:'password',current_password:current.value,new_password:next.value});current.value=next.value='';cleanup();location.reload();},true));
  account.append(button('복구 코드 발급',async()=>{const r=await api('account',{action:'issue-recovery',current_password:current.value});current.value='';credentialModal('복구 코드 발급','복구 코드: '+r.recovery_code+'\n안전한 곳에 별도로 보관해 주세요.');},true));
  const endAll=button('내 모든 세션 종료',async()=>{await api('account',{action:'revoke'});cleanup();location.reload();},true);
  endAll.className='secondary danger-action';account.append(endAll);
  account.append(el('p','접속 코드는 학생에게 개별 전달해 주세요. 인터넷 공개 운영은 HTTPS 설정과 학교 개인정보 처리 안내를 완료한 뒤 진행해 주세요.',{className:'muted'}));
  // MENU-M7: notification status and a way to the notification settings page (online only).
  // The frame and button are drawn first; the two status lines fill in after the read.
  if(isCloudMode()){
    const notify=el('div',null,{className:'settings-notify'});
    const lines=el('div',null,{className:'settings-notify-lines'});
    lines.append(el('p','알림 상태를 불러오는 중입니다.',{className:'muted'}));
    notify.append(el('h3','알림'),lines,button('알림 설정 열기',()=>navigateTo('/notifications.html'),true),
      el('p',"로그인 주소를 인증했다면 알림 설정에서 '로그인 주소로 받기'를 눌러 인증번호 없이 요약 이메일을 켤 수 있습니다.",{className:'utility-help'}),
      el('p','다른 주소로 받으려면 그 주소를 인증번호로 확인합니다.',{className:'utility-help'}));
    account.append(notify);
    const viewAtStart=currentView;
    api('notifications/settings').then(info=>{
      if(currentView!==viewAtStart)return;
      const digestOn=info.email_digest_enabled===true&&info.email_verified===true;
      lines.replaceChildren(
        el('p','푸시 알림: '+(info.push_enabled===true?'켜짐':'꺼짐')),
        el('p','이메일 요약: '+(digestOn?'켜짐'+(info.email_masked?' · '+info.email_masked:''):'꺼짐')));
    }).catch(()=>{
      if(currentView!==viewAtStart)return;
      lines.replaceChildren(el('p','알림 상태를 불러오지 못했습니다.',{className:'muted'}));
    });
  }

  if(typeof operationsView==='function')await operationsView(parent,{data,ai,records});
  // AI connection, online backup and data retention each have one home: this page.
  if(role==='teacher'&&!isCloudMode()&&typeof stage4AiProviderCard==='function')stage4AiProviderCard(ai);
  if(role==='teacher'&&typeof cloudBackupPanel==='function'){try{await cloudBackupPanel(records);}catch(error){showError(error);}}
  if(role==='teacher'&&classId&&typeof stage4RetentionCard==='function')stage4RetentionCard(records,classId);
  data.append(el('p','학생 기록은 과제별 제출 현황과 학생 홈에서 확인합니다. 점수 수정과 공개 작업은 변경 이력으로 보관합니다.',{className:'muted'}));

  const emailCard=[...parent.querySelectorAll('section')].find(section=>{
    const heading=[...section.children].find(child=>child.tagName==='H2');
    return heading&&heading.textContent.trim()==='내 이메일 인증';
  });
  if(emailCard){
    // Keep the "01 계정·보안" heading first; the email card belongs under it.
    emailCard.remove();
    const head=account.querySelector('.dashboard-card-head');
    if(head)account.replaceChildren(head,emailCard,...[...account.children].filter(node=>node!==head));
    else account.prepend(emailCard);
  }
}
function studentHome(parent) {
  const box=card(parent,'오늘의 과제·학습 기록');
  box.append(el('p','오늘 해야 할 일과 이어서 할 활동을 한곳에 모았어요.',{className:'muted'}));
  const toolbar=el('div',null,{className:'student-home-toolbar'});
  box.append(toolbar);
  const group=field(toolbar,'활동 보기','studentHomeFilter','','select');
  [['now','지금 할 일'],['done','완료한 활동'],['all','전체 활동']].forEach(([v,label])=>option(group,v,label));
  group.value='all';
  const refreshButton=button('활동 새로고침',async()=>{await refresh();render('student-home');},true);
  refreshButton.className='secondary student-home-refresh';
  toolbar.append(refreshButton);
  const summary=el('p','활동을 불러오는 중이에요.',{className:'student-activity-summary'});
  summary.setAttribute('role','status');summary.setAttribute('aria-live','polite');
  const alerts=el('div',null,{className:'student-home-alerts'});
  const items=el('div',null,{className:'student-activity-list'});
  box.append(summary,alerts,items);

  let stopped=false;
  const studentHomeCleanup=[];
  cleanup=()=>{stopped=true;studentHomeCleanup.forEach(remove=>{try{remove();}catch{}});};
  const ownerKey=user&&user.id?String(user.id)+':':'';
  const activities=[],seen=new Set();
  const sourceErrors={tasks:'',games:'',inquiry:'',quests:''};
  let loading=true;

  function addActivity(activity){
    if(!activity||seen.has(activity.key))return;
    seen.add(activity.key);activities.push(activity);
  }
  function assignmentActivity(a){
    const resubmitted=a.submission_status==='resubmission_complete';
    const submitted=resubmitted||a.submission_status==='submitted';
    const revision=a.submission_status==='revision_allowed';
    const draft=a.submission_status==='draft';
    const scheduled=a.state==='scheduled';
    const past=!submitted&&!revision&&['closed','ended'].includes(a.state);
    let statusText='아직 하지 않았어요';
    let next='문제를 읽고 답을 써 보세요.';
    if(submitted){
      const submittedText=resubmitted?'다시 제출했어요':'제출했어요';
      statusText=a.grading_status==='published'?submittedText+' · 피드백이 공개되었어요':submittedText+' · 선생님 확인을 기다려요';
      next=a.grading_status==='published'?'공개된 피드백을 확인해 보세요.':'선생님이 확인하면 피드백을 볼 수 있어요.';
    }else if(revision){
      statusText='다시 고칠 수 있어요';
      next='선생님 안내를 보고 답안을 고쳐 보세요.';
    }else if(past){
      statusText='마감된 과제예요';
      next='선생님께 마감을 물어보세요.';
    }else if(draft){
      statusText='쓰는 중이에요';
      next='쓰던 답안을 이어서 써 보세요.';
    }else if(scheduled){
      statusText='아직 시작하지 않았어요';
      next='선생님이 시작하면 답을 쓸 수 있어요.';
    }
    addActivity({
      key:ownerKey+'assignment:'+a.id,
      kind:'assignment',
      kindLabel:'평가 과제',
      title:a.title||'이름 없는 과제',
      status:statusText,
      dueAt:a.due_at||null,
      next,
      complete:submitted,
      past,
      scheduled,
      state:submitted?'submitted':past?'past':draft?'draft':scheduled?'scheduled':revision?'revision':'pending',
      assignmentId:a.id,
      buttonLabel:'문제·답안·피드백 보기',
      open:()=>studentAnswer(parent,a.id)
    });
  }
  assignments.forEach(assignmentActivity);

  function generalTaskActivity(t){
    const rec=t.record||{};
    if(['exempted','cancelled'].includes(rec.status))return;
    const complete=['completed','verified'].includes(rec.status);
    const statusText=rec.status==='assigned'?'아직 하지 않았어요'
      :rec.status==='needs_revision'?'다시 해야 해요'
      :rec.status==='completed'?'선생님 확인을 기다려요'
      :'다 했어요';
    const next=rec.status==='assigned'?'일반 과제 화면에서 완료를 표시해요.'
      :rec.status==='needs_revision'?'선생님 안내를 읽고 다시 완료를 표시해요.'
      :rec.status==='completed'?'선생님이 확인하면 끝나요.'
      :'완료한 활동이에요.';
    addActivity({
      key:ownerKey+'general:'+t.id,
      kind:'general',
      kindLabel:'일반 과제',
      title:t.title||'일반 과제',
      status:statusText,
      dueAt:t.due_at||null,
      next,
      complete,
      past:false,
      state:complete?'submitted':rec.status==='needs_revision'?'revision':'pending',
      taskId:t.id,
      buttonLabel:'일반 과제 화면 열기',
      open:()=>openUtilityPanel('tasks','내 기록·설정','내 할 일·알림장')
    });
  }
  function gameActivity(game){
    if(!game||!game.id)return;
    addActivity({
      key:ownerKey+'game:'+game.id,
      kind:'game',
      kindLabel:'게임 활동',
      title:game.title||'학급 게임',
      status:'지금 참여할 수 있어요',
      dueAt:null,
      next:'게임 입장 화면에서 참여해요.',
      complete:false,
      past:false,
      state:'pending',
      gameId:game.id,
      buttonLabel:'게임 입장 화면 열기',
      open:()=>navigateTo('game-entry.html?game_id='+encodeURIComponent(game.id)+(game.class_id?'&class_id='+encodeURIComponent(game.class_id):''))
    });
  }
  function inquiryActivity(a){
    if(!a||!a.id)return;
    let statusText='활동 상태를 확인해 주세요';
    let next='선생님께 활동 상태를 물어보세요.';
    let past=false,scheduled=true;
    if(a.status==='in_progress'){
      statusText='지금 참여할 수 있어요';
      next='모둠 탐구실에서 모둠원과 함께 탐구를 이어가요.';
      past=false;scheduled=false;
    }else if(a.status==='paused'){
      statusText='일시 정지된 활동이에요';
      next='선생님의 안내를 기다려 주세요.';
      past=true;
    }else if(a.status==='finished'){
      statusText='끝난 활동이에요';
      next='지난 탐구 내용을 다시 볼 수 있어요.';
      past=true;
    }else if(a.status==='waiting'){
      statusText='아직 시작하지 않았어요';
      next='선생님이 활동을 시작하면 참여할 수 있어요.';
    }
    addActivity({
      key:ownerKey+'inquiry:'+a.id,
      kind:'inquiry',
      kindLabel:'탐구 활동',
      title:a.title||'탐구 활동',
      status:statusText,
      dueAt:null,
      next,
      // An activity status is not per-student completion. Never place inquiry
      // cards in 완료한 활동 without trustworthy student-specific completion.
      complete:false,
      past,
      scheduled,
      state:past?'past':scheduled?'scheduled':'pending',
      inquiryId:a.id,
      buttonLabel:'탐구실 바로 열기',
      open:()=>navigateTo('inquiry.html?activity_id='+encodeURIComponent(a.id))
    });
  }

  // MENU-M11: online only. The classroom-PC build has no quests, so it never reads them.
  const questsEnabled=()=>isCloudMode()&&typeof openStudentQuest==='function';
  function questActivity(q){
    if(!q||!q.material_id)return;
    const complete=q.status==='completed';
    const inProgress=q.status==='in_progress';
    addActivity({
      key:ownerKey+'quest:'+q.class_id+':'+q.material_id,
      kind:'quest',
      kindLabel:'퀘스트',
      title:q.title||'퀘스트',
      status:complete?'다 했어요':inProgress?'하는 중이에요':'아직 하지 않았어요',
      dueAt:null,
      next:complete?'다 마친 퀘스트예요.':inProgress?'하던 곳에서 이어서 해 보세요.':'카드를 읽고 선택지를 골라 보세요.',
      complete,
      past:false,
      scheduled:false,
      state:complete?'submitted':inProgress?'draft':'pending',
      questId:q.material_id,
      buttonLabel:complete?'다시 보기':inProgress?'이어서 하기':'퀘스트 열기',
      open:()=>openStudentQuest(q.class_id,q.material_id)
    });
  }

  function dueAtValue(value){
    if(!value)return null;
    const time=Date.parse(value);
    return Number.isFinite(time)?time:null;
  }
  function activitySort(a,b){
    if(a.complete!==b.complete)return a.complete?1:-1;
    const ad=dueAtValue(a.dueAt),bd=dueAtValue(b.dueAt);
    if(ad!==null||bd!==null)return (ad??Infinity)-(bd??Infinity)||String(a.title).localeCompare(String(b.title));
    return String(a.title).localeCompare(String(b.title));
  }
  function activityCard(activity){
    const item=el('section',null,{className:'student-activity-card'});
    item.dataset.activityKind=activity.kind;
    item.dataset.activityId=activity.key;
    item.dataset.activityState=activity.state||'pending';
    if(activity.assignmentId)item.dataset.assignmentId=activity.assignmentId;
    const isTask=activity.kind==='assignment'||activity.kind==='general'||activity.kind==='quest';
    if(isTask&&!activity.complete&&!activity.past&&!activity.scheduled)item.dataset.activityEmphasis='primary';
    const kind=el('span',activity.kindLabel,{className:'student-activity-kind'});
    const title=el('h3',activity.title,{className:'student-activity-title'});
    const stateLine=el('p',activity.status,{className:'student-activity-state'});
    item.append(kind,title,stateLine);
    if(activity.dueAt)item.append(el('p','마감 '+stamp(activity.dueAt),{className:'student-activity-due'}));
    item.append(el('p','다음 행동: '+activity.next,{className:'student-activity-next'}));
    item.dataset.metroKey='activity:'+activity.key;
    const action=button(activity.buttonLabel,()=>metroOpen(item,activity.open,()=>render('student-home')),true);
    action.className='student-activity-action';
    item.append(action);
    return item;
  }
  function drawActivities(){
    if(stopped)return;
    items.replaceChildren();
    alerts.replaceChildren();
    const value=group.value||'now';
    const visible=activities.filter(activity=>value==='all'||value==='done'&&activity.complete||value==='now'&&!activity.complete&&!activity.past&&!activity.scheduled).sort(activitySort);
    if(loading){
      summary.textContent='활동 정보를 확인하는 중이에요.';
    }else if(sourceErrors.tasks&&sourceErrors.games&&sourceErrors.inquiry){
      summary.textContent='활동 정보를 모두 확인하지 못했어요. 확인된 활동만 보여 드려요.';
    }else if(sourceErrors.tasks||sourceErrors.games||sourceErrors.inquiry||sourceErrors.quests){
      summary.textContent='일부 활동을 확인하지 못했어요. 확인된 활동만 보여 드려요.';
    }else{
      summary.textContent=value==='done'?'완료한 활동을 모았어요.':value==='all'?'모든 활동을 모았어요.':'지금 해야 할 활동을 모았어요.';
    }
    if(!visible.length){
      const partial=Boolean(sourceErrors.tasks||sourceErrors.games||sourceErrors.inquiry||sourceErrors.quests);
      const message=loading?'활동을 불러오는 중이에요.'
        :partial&&value==='done'?'확인된 완료 활동이 없어요.'
        :partial&&value==='all'?'확인된 활동이 없어요.'
        :partial?'확인된 지금 할 일이 없어요.'
        :value==='done'?'완료한 활동이 아직 없어요.'
        :value==='all'?'아직 배정된 활동이 없어요.'
        :'지금 할 일이 없어요.';
      items.append(el('p',message,{className:'student-activity-empty'}));
    }else{
      [['tasks','해야 할 과제',activity=>activity.kind==='assignment'||activity.kind==='general'||activity.kind==='quest'],
        ['together','함께 하는 활동',activity=>activity.kind==='game'||activity.kind==='inquiry']].forEach(([key,title,matches])=>{
        const grouped=visible.filter(matches);
        if(!grouped.length)return;
        const groupBox=el('section',null,{className:'student-activity-group'});
        groupBox.dataset.group=key;
        groupBox.append(el('h3',title,{className:'student-activity-group-title'}));
        grouped.forEach(activity=>groupBox.append(activityCard(activity)));
        items.append(groupBox);
      });
    }
    if(!loading&&(sourceErrors.tasks||sourceErrors.games||sourceErrors.inquiry||sourceErrors.quests)){
      const errorText=[sourceErrors.tasks,sourceErrors.games,sourceErrors.inquiry,sourceErrors.quests].filter(Boolean).join(' ');
      const warning=el('p',errorText,{className:'student-activity-warning'});
      warning.setAttribute('role','status');alerts.append(warning);
      alerts.append(button('다시 확인',()=>retryActivities(),true));
    }
  }
  async function retryActivities(){
    if(stopped)return;
    sourceErrors.tasks='';sourceErrors.games='';sourceErrors.inquiry='';sourceErrors.quests='';
    loading=true;
    drawActivities();
    await loadExtraActivities().catch(()=>{if(!stopped){loading=false;sourceErrors.tasks='일반 과제 정보를 확인하지 못했어요.';sourceErrors.games='게임 활동 정보를 확인하지 못했어요.';sourceErrors.inquiry='탐구 활동 정보를 확인하지 못했어요.';drawActivities();}});
  }
  async function loadExtraActivities(){
    const [taskResult,gameResult,inquiryResult,questResult]=await Promise.allSettled([
      api('general-tasks'),
      (async()=>{
        const response=await fetch('/api/games/participation',{cache:'no-store'});
        let data={};try{data=await response.json();}catch(error){}
        if(response.status===401){resumeSession=true;showLoginView({animate:false});}
        if(!response.ok)throw new Error(data.error||'게임 정보를 불러오지 못했습니다.');
        return Array.isArray(data.games)?data.games:[];
      })(),
      (async()=>{
        const response=await fetch('/api/inquiry/student-activities',{cache:'no-store'});
        let data={};try{data=await response.json();}catch(error){}
        if(response.status===401){resumeSession=true;showLoginView({animate:false});}
        if(!response.ok)throw new Error(data.error||'탐구 활동 정보를 불러오지 못했습니다.');
        return Array.isArray(data.activities)?data.activities:[];
      })(),
      questsEnabled()?api('interactive-material-runs'):Promise.resolve(null)
    ]);
    if(stopped)return;
    if(taskResult.status==='fulfilled'&&Array.isArray(taskResult.value))taskResult.value.forEach(generalTaskActivity);
    else sourceErrors.tasks='일반 과제 정보를 확인하지 못했어요.';
    if(gameResult.status==='fulfilled'&&Array.isArray(gameResult.value))gameResult.value.forEach(gameActivity);
    else sourceErrors.games='게임 활동 정보를 확인하지 못했어요.';
    if(inquiryResult.status==='fulfilled'&&Array.isArray(inquiryResult.value))inquiryResult.value.forEach(inquiryActivity);
    else sourceErrors.inquiry='탐구 활동 정보를 확인하지 못했어요.';
    if(questsEnabled()){
      if(questResult.status==='fulfilled'&&Array.isArray(questResult.value))questResult.value.forEach(questActivity);
      else sourceErrors.quests='퀘스트를 불러오지 못했어요.';
    }
    loading=false;drawActivities();
  }
  group.onchange=drawActivities;
  drawActivities();
  loadExtraActivities().catch(()=>{if(!stopped){loading=false;sourceErrors.tasks='일반 과제 정보를 확인하지 못했어요.';sourceErrors.games='게임 활동 정보를 확인하지 못했어요.';sourceErrors.inquiry='탐구 활동 정보를 확인하지 못했어요.';drawActivities();}});

  const links=el('nav',null,{className:'student-home-links'});
  links.setAttribute('aria-label','내 기록·설정');
  links.append(el('p','내 기록·설정',{className:'student-home-links-title'}));
  if(typeof studentPrivacyView==='function')links.append(button('개인정보 안내·내 요청',()=>openUtilityPanel('privacy','내 기록·설정','개인정보 안내·내 요청'),true));
  if(typeof studentTasksView==='function')links.append(button('내 할 일·알림장 확인',()=>openUtilityPanel('tasks','내 기록·설정','내 할 일·알림장'),true));
  if(typeof studentPortfolioView==='function')links.append(button('내 성장 포트폴리오',()=>openUtilityPanel('portfolio','내 기록·설정','내 성장 포트폴리오'),true));
  if(typeof studentPicturePasswordView==='function'&&isCloudMode())links.append(button('그림 비밀번호 설정',()=>openUtilityPanel('picture','내 기록·설정','그림 비밀번호'),true));
  if(typeof renderViewSettingsPanel==='function')links.append(button('화면 맞춤·접근성 설정',()=>openUtilityPanel('settings','내 기록·설정','화면 맞춤·접근성 설정'),true));
  if(links.children.length>1)box.append(links);
  if(typeof classroomDiagnosticStudentHome==='function')classroomDiagnosticStudentHome(parent);

  const offlineCard=foldCard(parent,'오프라인 보관 과제');
  const offlineStatus=el('p','',{className:'muted'}),offlineList=el('div');
  add(offlineCard,
    el('p','온라인일 때 연 과제 1개를 이 기기에 암호화해 보관합니다. 보관 기간은 7일이며, 문제·안내·마감과 내 답안만 포함합니다. 첨부 파일·미디어·다른 학생 자료·제출 이력은 보관하지 않습니다.'),
    offlineStatus,offlineList);
  function onlineStateText(){
    return typeof navigator!=='undefined'&&navigator.onLine===false
      ?'지금 오프라인입니다. 보관된 과제는 서버 연결 없이 열 수 있습니다.'
      :'온라인입니다. 과제를 열면 이 기기의 오프라인 보관본이 최신 내용으로 갱신됩니다.';
  }
  async function drawOffline(){
    if(stopped)return;
    offlineStatus.textContent=onlineStateText();
    offlineList.replaceChildren();
    if(typeof EssayOffline==='undefined'||!EssayOffline.ready()){
      offlineCard.open=false;
      offlineList.append(el('p','로그인 후 기기 보관 키를 받으면 오프라인 보관 과제를 사용할 수 있습니다.',{className:'muted'}));
      return;
    }
    let rows=[];
    try{rows=await EssayOffline.listSnapshots();}
    catch(error){offlineCard.open=false;offlineList.append(el('p','오프라인 보관 목록을 확인하지 못했습니다. '+error.message,{className:'error'}));return;}
    if(!rows.length){offlineCard.open=false;offlineList.append(el('p','아직 이 기기에 보관한 과제가 없습니다. 온라인에서 과제를 열면 자동으로 보관됩니다.',{className:'muted'}));return;}
    offlineCard.open=true;
    rows.forEach(row=>{
      const item=el('div',null,{className:'card student-offline-item'});
      add(item,el('h3',row.title||'제목을 확인할 수 없는 보관본'),el('p',(row.subject?row.subject+' · ':'')+'보관 '+stamp(row.savedAt)+' · 만료 '+stamp(row.expiresAt)));
      if(row.dueAt)item.append(el('p','마감 '+stamp(row.dueAt)));
      const actions=el('div',null,{className:'toolbar'});
      if(!row.corrupt)actions.append(button('오프라인으로 열기',()=>studentAnswer(parent,row.assignmentId,{offline:true})));
      actions.append(button('이 기기에서 삭제',async()=>{if(!await appConfirm('서버의 문제와 답안은 유지됩니다. 이 기기의 오프라인 보관본을 삭제할까요?',{okLabel:'삭제',danger:true}))return;await EssayOffline.removeSnapshot(row.assignmentId);await drawOffline();},true));
      item.append(actions);
      if(row.corrupt)item.append(el('p','이 보관본은 해독할 수 없습니다. 삭제 후 온라인에서 다시 열어 주세요.',{className:'error'}));
      offlineList.append(item);
    });
  }
  const onConnectionChange=()=>{drawOffline().catch(()=>{});};
  if(typeof window!=='undefined'&&window.addEventListener){
    window.addEventListener('online',onConnectionChange);
    window.addEventListener('offline',onConnectionChange);
    studentHomeCleanup.push(()=>{window.removeEventListener('online',onConnectionChange);window.removeEventListener('offline',onConnectionChange);});
  }
  drawOffline().catch(()=>{});
}
// B08: students see published 수업 -> 단원 -> 차시 in 내 수업. Progress is
// derived only from assignment submission records; opening an activity is not
// completion.
async function studentCoursesView(parent) {
  await leaveCurrentView();
  parent.replaceChildren();

  const offline=offlineSession||(typeof EssayOffline!=='undefined'&&EssayOffline.isOffline());
  const box=card(parent,'수업·차시');
  const statusLine=el('p',offline?'오프라인 보관 수업을 불러오는 중이에요.':'공개된 수업을 불러오는 중이에요.',{className:'muted'});
  statusLine.setAttribute('role','status'); statusLine.setAttribute('aria-live','polite');
  const listBox=el('div',null,{className:'student-course-list'});
  const localBox=el('div',null,{className:'student-offline-course-list'});
  box.append(
    el('p',offline?'오프라인 모드입니다. 이 기기에 저장한 수업과 첨부만 열 수 있고, 답안은 기기에 초안으로 저장됩니다. 서버 저장·제출·탐구 활동·게임은 연결 후 이용해 주세요.':'선생님이 공개한 수업을 단원과 차시 순서대로 보여 줍니다. 과제 제출 기록만 진도로 계산하고, 탐구 활동·게임 화면을 열어 본 것은 완료나 성취로 계산하지 않습니다.',{className:'muted'}),
    el('p','오프라인 보관은 수업 1개 50MB, 기기 전체 150MB, 3수업까지 7일간 유지됩니다. 한도를 넘는 첨부는 저장하지 않고 목록에 표시합니다.',{className:'muted'}),
    statusLine,listBox,localBox);

  let stopped=false;
  cleanup=()=>{stopped=true;};
  const refreshButton=button(offline?'연결 다시 확인':'수업 새로고침',()=>{
    if(offline){
      reconnectOffline().then(reconnected=>{
        if(!reconnected&&!stopped)notice('아직 연결되지 않았습니다. 저장한 수업은 계속 열 수 있습니다.',true);
      }).catch(showError);
      return;
    }
    load();
  },true);
  box.append(refreshButton);
  box.append(button('과제 목록으로',()=>render('student-home')));

  const inquiryStatusText=value=>({waiting:'아직 시작하지 않았어요',in_progress:'지금 참여할 수 있어요',paused:'일시 정지된 활동이에요',finished:'끝난 활동이에요'}[value]||'활동 상태를 확인해 주세요');
  const submissionText=value=>({submitted:'제출 확인됨',resubmission_complete:'재제출 확인됨',revision_allowed:'다시 고칠 수 있어요',draft:'쓰는 중이에요'}[value]||'아직 제출 기록이 없어요');
  const formatBytes=value=>{const size=Number(value)||0;return size>=1024*1024?(size/1024/1024).toFixed(1)+'MB':size>=1024?Math.round(size/1024)+'KB':size+'B';};

  function assignmentLine(item,course){
    const record=course?.assignments?.[item.assignment_id]?.assignment||item.assignment_status||{};
    let text=submissionText(record.submission_status);
    if(record.state==='scheduled')text='아직 시작하지 않았어요';
    else if(['closed','ended'].includes(record.state)&&!['submitted','resubmission_complete'].includes(record.submission_status))text='마감된 과제예요';
    if(record.grading_status==='published')text+=' · 피드백이 공개되었어요';
    if(course)text+=' · 오프라인 저장 시점';
    return text;
  }
  async function openAttachment(file){
    try{
      const data=await EssayOffline.getFile(file.attachment_id,file.sha256,file.name);
      if(!data)throw Error('첨부가 기기에 없거나 만료되었습니다.');
      const url=URL.createObjectURL(new Blob([data.bytes],{type:data.mime}));
      const opened=window.open(url,'_blank','noopener');
      if(!opened)throw Error('새 창을 열 수 없습니다. 팝업 차단을 확인해 주세요.');
      setTimeout(()=>URL.revokeObjectURL(url),60000);
    }catch(error){showError(error);}
  }
  function attachmentRows(row,item,course){
    const rows=Array.isArray(item.attachments)?item.attachments:[];
    if(!rows.length)return;
    const box=el('div',null,{className:'student-course-attachments'});
    box.append(el('p','문제 첨부',{className:'muted'}));
    rows.forEach(file=>{
      if(file.stored)box.append(button('첨부 열기 · '+(file.name||'첨부'),()=>openAttachment(file),true));
      else box.append(el('p','첨부 미포함 · '+(file.name||'첨부')+' ('+formatBytes(file.bytes)+') · '+(file.reason||'용량 또는 다운로드 제한'),{className:'muted'}));
    });
    row.append(box);
  }

  function itemCard(item,offering,course){
    const row=el('div',null,{className:'student-course-item'});
    const kindLabel={assignment:'과제',inquiry:'탐구 활동',game:'게임 활동',quest:'퀘스트',material:'교육과정 자료'}[item.kind]||'자료';
    const title=item.label||item.title||item.code||(item.kind==='assignment'?'연결된 과제':kindLabel);
    row.append(el('h4',kindLabel+' · '+title));
    if(item.kind==='assignment'){
      row.append(el('p',assignmentLine(item,course),{className:'student-course-state'}));
      const due=course?.assignments?.[item.assignment_id]?.assignment?.due_at||item.assignment_status?.due_at;
      if(due)row.append(el('p','마감 '+stamp(due),{className:'muted'}));
      if(item.assignment_id)row.append(button('문제·답안 열기',()=>studentAnswer(parent,item.assignment_id,course?{offline:true,offeringId:offering.id,attachments:item.attachments||[]}:{}),true));
      else row.append(el('p','이 과제는 아직 열 수 없습니다. 선생님께 확인해 주세요.',{className:'muted'}));
      attachmentRows(row,item,course);
    }else if(item.kind==='inquiry'){
      row.append(el('p',course?'오프라인에서는 탐구 활동을 열 수 없습니다. 연결 후 참여해 주세요.':inquiryStatusText(item.inquiry_status),{className:'student-course-state'}));
      row.append(el('p','활동을 열어 본 것은 완료로 계산하지 않습니다.',{className:'muted'}));
      if(item.activity_id&&!course)row.append(button('탐구실 열기',()=>navigateTo('inquiry.html?activity_id='+encodeURIComponent(item.activity_id))));
    }else if(item.kind==='game'){
      row.append(el('p',course?'오프라인에서는 게임 활동을 열 수 없습니다. 연결 후 참여해 주세요.':'수업에 연결된 게임 활동입니다. 참여 기록은 학습 완료를 뜻하지 않습니다.',{className:'student-course-state'}));
      if(item.game_id&&!course)row.append(button('게임 입장 화면 열기',()=>navigateTo('game-entry.html?game_id='+encodeURIComponent(item.game_id)+'&class_id='+encodeURIComponent(offering.class_id||''))));
      if(item.assignment_id)row.append(button('게임 성찰 과제 열기',()=>studentAnswer(parent,item.assignment_id,course?{offline:true,offeringId:offering.id,attachments:item.attachments||[]}:{})));
    }else if(item.kind==='quest'){
      const questText={not_started:'아직 하지 않았어요',in_progress:'하는 중이에요',completed:'다 했어요'};
      const questButton={not_started:'퀘스트 열기',in_progress:'이어서 하기',completed:'다시 보기'};
      const state=questText[item.quest_status]?item.quest_status:'not_started';
      row.append(el('p',course?'오프라인에서는 퀘스트를 열 수 없습니다. 연결 후 참여해 주세요.':questText[state],{className:'student-course-state'}));
      if(item.material_id&&!course&&typeof openStudentQuest==='function')row.append(button(questButton[state],()=>openStudentQuest(offering.class_id||'',item.material_id),true));
    }else{
      if(item.code)row.append(el('p','기준 '+item.code+(item.subject?' · '+item.subject:''),{className:'student-course-state'}));
      if(item.body)row.append(el('p',item.body,{className:'muted'}));
      row.append(el('p','자료 열람은 학습 완료나 성취로 계산하지 않습니다.',{className:'muted'}));
    }
    return row;
  }

  function offeringCard(offering,course){
    const section=el('section',null,{className:'card student-course-offering'});
    section.append(el('h3',offering.title||'이름 없는 수업'));
    const meta=[offering.subject,offering.grade_band].filter(Boolean).join(' · ');
    if(meta)section.append(el('p',meta,{className:'muted'}));
    if(offering.overview)section.append(el('p',offering.overview));
    let submitted=0,total=0;
    if(course){
      const details=Object.values(course.assignments||{}).filter(Boolean);
      total=details.length;
      submitted=details.filter(detail=>['submitted','resubmission_complete'].includes(detail?.answer?.submission_status)).length;
    }else{
      const progress=offering.progress||{};
      submitted=Number(progress.assignment_submitted||0);total=Number(progress.assignment_total||0);
    }
    section.append(el('p','과제 제출 확인 '+submitted+' / '+total,{className:'student-course-progress'}));
    if(course)section.append(el('p','오프라인 저장본입니다. 진도는 저장 시점 기준이며 서버에서 다시 확인해야 합니다.',{className:'muted'}));
    else if(offering.progress?.notice)section.append(el('p',offering.progress.notice,{className:'muted'}));
    const units=Array.isArray(offering.units)?offering.units:[];
    if(!units.length){empty(section,'이 수업에는 아직 공개된 단원이 없습니다.');return section;}
    units.forEach((unit,unitIndex)=>{
      const unitBox=el('section',null,{className:'student-course-unit'});
      unitBox.append(el('h4',(unitIndex+1)+'단원 · '+(unit.title||'단원')));
      const sessions=Array.isArray(unit.sessions)?unit.sessions:[];
      if(!sessions.length){empty(unitBox,'이 단원에는 아직 차시가 없습니다.');unitBox.classList.add('muted');}
      sessions.forEach((session,sessionIndex)=>{
        const sessionBox=el('div',null,{className:'student-course-session'});
        sessionBox.append(el('h5',(sessionIndex+1)+'차시 · '+(session.title||'차시')));
        if(session.goal)sessionBox.append(el('p','목표: '+session.goal,{className:'muted'}));
        const items=Array.isArray(session.items)?session.items:[];
        if(!items.length)empty(sessionBox,'연결된 활동·자료가 없습니다.');
        items.forEach(item=>sessionBox.append(itemCard(item,offering,course)));
        unitBox.append(sessionBox);
      });
      section.append(unitBox);
    });
    return section;
  }

  async function prepareOffline(offering,trigger){
    trigger.disabled=true;
    trigger.textContent='오프라인 준비 중…';
    try{
      const detail=await api('course-offering-detail?id='+encodeURIComponent(offering.id));
      const assignments={},files=[],skipped=[];
      for(const unit of detail.units||[])for(const session of unit.sessions||[])for(const item of session.items||[]){
        if(item.kind!=='assignment'||!item.assignment_id)continue;
        const assignmentId=item.assignment_id;
        let assignmentDetail;
        try{assignmentDetail=await api('detail?assignment_id='+encodeURIComponent(assignmentId));}
        catch(error){skipped.push({attachment_id:'assignment:'+assignmentId,assignment_id:assignmentId,name:item.label||'과제',reason:'과제를 불러오지 못했습니다.'});continue;}
        assignments[assignmentId]=assignmentDetail;
        for(const file of assignmentDetail.problem?.attachments||[]){
          if(!file?.id)continue;
          try{
            const bytes=await apiBytes('attachment?id='+encodeURIComponent(file.id)+'&assignment_id='+encodeURIComponent(assignmentId));
            files.push({attachment_id:file.id,assignment_id:assignmentId,name:file.name,mime:file.mime,sha256:file.sha256,bytes});
          }catch(error){
            skipped.push({attachment_id:file.id,assignment_id:assignmentId,name:file.name,mime:file.mime,sha256:file.sha256,bytes:file.bytes,reason:'첨부를 내려받지 못했습니다.'});
          }
        }
      }
      const result=await EssayOffline.prepareCourse(detail,assignments,files,skipped);
      notice('수업을 오프라인에 준비했습니다. 첨부 '+result.storedFiles+'개 저장, '+result.omittedFiles.length+'개는 저장하지 못했습니다.');
      await load();
    }catch(error){
      showError(error);
    }finally{
      trigger.disabled=false;trigger.textContent='오프라인 준비';
    }
  }

  async function localSummaries(){
    if(!offlineReady())return [];
    try{return await EssayOffline.courseSummaries();}catch{return [];}
  }
  async function showLocalCourse(id){
    listBox.replaceChildren();
    localBox.hidden=true;
    const back=button('수업 목록으로',()=>{localBox.hidden=false;load();},true);
    listBox.append(back);
    try{
      const course=await EssayOffline.getCourse(id);
      if(!course)throw Error('오프라인 저장본이 없거나 만료되었습니다. 온라인에서 다시 준비해 주세요.');
      listBox.append(offeringCard({...course.offering,units:course.units},course));
    }catch(error){listBox.append(el('p',error.message,{className:'error'}));}
  }
  function localCard(summary){
    const row=el('section',null,{className:'card student-offline-course'});
    row.append(el('h4',summary.title||'오프라인 수업'));
    const meta=[summary.subject,summary.gradeBand].filter(Boolean).join(' · ');
    if(meta)row.append(el('p',meta,{className:'muted'}));
    row.append(el('p','수업 '+summary.assignmentCount+'개 · 첨부 '+summary.fileCount+'개'+(summary.omittedCount?' · 미포함 '+summary.omittedCount+'개':'')+' · '+formatBytes(summary.bytes),{className:'muted'}));
    row.append(el('p','저장 '+stamp(summary.savedAt)+' · 만료 '+stamp(summary.expiresAt)+(summary.remoteStatus==='archived'?' · 서버에서 공개 취소됨':''),{className:'muted'}));
    if(summary.remoteStatus==='archived')row.append(el('p','선생님이 공개를 취소한 수업입니다. 기기에 저장된 내용은 삭제할 때까지 남아 있습니다.',{className:'student-course-state'}));
    row.append(button('오프라인 수업 열기',()=>showLocalCourse(summary.id),true));
    row.append(button('이 기기에서 삭제',async()=>{if(!await appConfirm('서버 자료는 유지됩니다. 이 기기에 저장한 수업과 첨부를 삭제할까요?',{okLabel:'삭제',danger:true}))return;await EssayOffline.removeCourse(summary.id);await load();},true));
    return row;
  }
  async function loadLocal(){
    if(!offlineReady()){localBox.hidden=true;return;}
    const summaries=await localSummaries();
    localBox.replaceChildren();
    if(!summaries.length){localBox.hidden=true;return;}
    localBox.hidden=false;
    localBox.append(el('h3','오프라인 보관 수업'));
    if(!offline&&navigator.connection?.saveData)localBox.append(el('p','데이터 절약 모드가 켜져 있어 새 자료를 자동으로 받지 않습니다. 오프라인 준비를 직접 눌러 주세요.',{className:'muted'}));
    summaries.forEach(summary=>localBox.append(localCard(summary)));
  }

  async function load(){
    if(stopped)return;
    listBox.replaceChildren();
    statusLine.textContent=offline?'오프라인 보관 수업을 불러오는 중이에요.':'공개된 수업을 불러오는 중이에요.';
    if(offline){
      await loadLocal();
      const summaries=await localSummaries();
      statusLine.textContent=summaries.length?'오프라인 보관 수업 '+summaries.length+'개입니다.':'이 기기에 저장한 수업이 없습니다. 연결 후 수업 화면에서 오프라인 준비를 눌러 주세요.';
      return;
    }
    let offerings=[];
    try{
      const result=await api('course-offerings');
      offerings=Array.isArray(result.offerings)?result.offerings:[];
    }catch(error){
      if(!stopped)statusLine.textContent='수업 정보를 불러오지 못했어요. '+error.message+' 오프라인 보관 수업은 아래에서 열 수 있습니다.';
      await loadLocal();
      return;
    }
    if(stopped)return;
    await loadLocal();
    if(!offerings.length){
      statusLine.textContent='아직 공개된 수업이 없어요. 선생님이 수업을 공개하면 여기에 표시됩니다.';
      return;
    }
    const summaries=await localSummaries(),byId=new Map(summaries.map(summary=>[summary.id,summary]));
    statusLine.textContent='공개된 수업 '+offerings.length+'개를 확인했어요.';
    offerings.forEach(offering=>{
      const section=offeringCard(offering,null),summary=byId.get(offering.id);
      const offlineRow=el('div',null,{className:'student-course-offline-actions'});
      if(summary){
        offlineRow.append(el('p','오프라인 저장됨 · 첨부 '+summary.fileCount+'개'+(summary.omittedCount?' · 미포함 '+summary.omittedCount+'개':'')+' · '+formatBytes(summary.bytes)+' · 만료 '+stamp(summary.expiresAt),{className:'muted'}));
        const prep=button('오프라인 새로 준비',()=>prepareOffline(offering,prep));
        offlineRow.append(prep,button('오프라인 보관 삭제',async()=>{if(!await appConfirm('서버 자료는 유지됩니다. 이 기기에 저장한 수업과 첨부를 삭제할까요?',{okLabel:'삭제',danger:true}))return;await EssayOffline.removeCourse(offering.id);await load();},true));
      }else{
        offlineRow.append(el('p','이 수업을 기기에 저장하면 연결이 끊긴 동안 문제·자료·첨부를 열고 답안 초안을 쓸 수 있습니다. 제출은 연결 후에만 가능합니다.',{className:'muted'}));
        const prep=button('오프라인 준비',()=>prepareOffline(offering,prep),true);
        offlineRow.append(prep);
      }
      section.append(offlineRow);
      listBox.append(section);
    });
  }
  load();
}
// Comparison-report A03: a weekly calendar built only from schedule fields the
// server already stores. It deliberately has no timetable/period model, so an
// empty week stays empty instead of showing a guessed class schedule.
function weeklyCalendarDate(value) {
  if (value === null || value === undefined || value === '') return null;
  const date = value instanceof Date ? new Date(value.getTime()) : new Date(value);
  return Number.isFinite(date.getTime()) ? date : null;
}
function weeklyCalendarDayKey(date) {
  const pad = value => String(value).padStart(2, '0');
  return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate());
}
function weeklyCalendarTime(date) {
  const pad = value => String(value).padStart(2, '0');
  return pad(date.getHours()) + ':' + pad(date.getMinutes());
}
function weeklyCalendarWeekStart(base) {
  const date = new Date(base.getFullYear(), base.getMonth(), base.getDate());
  const weekday = date.getDay(); // Sunday = 0
  date.setDate(date.getDate() + (weekday === 0 ? -6 : 1 - weekday));
  return date;
}
function weeklyCalendarRangeLabel(start) {
  const end = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 6);
  const left = start.getFullYear() + '년 ' + (start.getMonth() + 1) + '월 ' + start.getDate() + '일';
  const right = start.getFullYear() === end.getFullYear()
    ? (end.getMonth() + 1) + '월 ' + end.getDate() + '일'
    : end.getFullYear() + '년 ' + (end.getMonth() + 1) + '월 ' + end.getDate() + '일';
  return left + ' – ' + right;
}
async function weeklyCalendarView(parent) {
  await leaveCurrentView();
  parent.replaceChildren();
  setNavContext(role==='teacher'?'수업하기':'내 수업',role==='teacher'?'주간 수업 달력':'주간 일정');
  renderPrimaryNav();

  let stopped = false;
  cleanup = () => { stopped = true; };
  let weekOffset = 0;
  let loading = true;
  let events = [];
  let errors = [];
  let missing = {assignments: 0, tasks: 0, announcements: 0};
  let scheduleEntries = [];
  let scheduleClasses = [];
  let editingScheduleId = null;
  // CALHOLI: national holidays (bundled file) for the teacher calendar only.
  let holidayData = null;
  let holidays = new Map();
  // CALMONTH: the week/month/year switch exists only on the teacher page that loaded teacher-calendar.js.
  // Everyone else keeps the plain week view below, untouched.
  const teacherCal = role === 'teacher' && typeof window !== 'undefined' && window.TeacherCalendar ? window.TeacherCalendar : null;
  const CAL_VIEW_KEY = 'thinkgrow-teacher-calendar-view';
  let calView = 'week';
  let cursor = new Date();
  let selectedDay = null;
  let selectedBar = '';
  let focusKey = '';
  let calItems = [];
  if (teacherCal) {
    try {
      const savedView = localStorage.getItem(CAL_VIEW_KEY);
      if (savedView === 'month' || savedView === 'year') calView = savedView;
    } catch (error) { calView = 'week'; }
  }

  const box = card(parent,'주간 ' + (role === 'teacher' ? '수업' : '일정') + ' 달력');
  const intro = el('p','저장된 과제 시작·마감, 일반 과제 마감, 알림장 게시 시각과 학급 주간 시간표·게임/탐구 일정을 함께 보여 줍니다. 저장되지 않은 날짜나 교시는 임의로 만들지 않습니다.',{className:'week-calendar-note'});
  const scope = el('p',role === 'teacher'
    ? '내가 접근할 수 있는 모든 학급을 한 주에 모아 봅니다.'
    : '내가 받은 과제와 내 학급의 게시 일정·시간표만 표시합니다.',{className:'week-calendar-scope'});
  const controls = el('div',null,{className:'week-calendar-controls',role:'group',ariaLabel:'달력 주 이동'});
  const previous = button('이전 주',()=>{
    if (teacherCal && calView === 'year') { moveYear(-1); return; }
    if (teacherCal && calView === 'month') { moveMonth(-1); return; }
    weekOffset -= 1;renderView();
  },true);
  const today = button('이번 주',()=>{
    if (teacherCal && calView === 'year') { moveYear(0); return; }
    if (teacherCal && calView === 'month') { moveMonth(0); return; }
    weekOffset = 0;renderView();
  },true);
  const next = button('다음 주',()=>{
    if (teacherCal && calView === 'year') { moveYear(1); return; }
    if (teacherCal && calView === 'month') { moveMonth(1); return; }
    weekOffset += 1;renderView();
  },true);
  const range = el('p',null,{className:'week-calendar-range'});
  range.setAttribute('role','status');
  add(controls,previous,today,next,range);
  const legend = el('div',null,{className:'week-calendar-legend'});
  [['assignment-start','과제 시작'],['assignment-due','과제 마감'],['task-due','일반 과제 마감'],['announcement','알림장 게시'],['timetable','시간표'],['schedule-game','게임 일정'],['schedule-inquiry','탐구 일정'],['schedule-activity','활동 일정']].forEach(([kind,label])=>{
    legend.append(el('span',label,{className:'week-calendar-key week-calendar-key-'+kind}));
  });
  if (teacherCal) [['holiday','공휴일'],['academic','학사 일정']].forEach(([kind,label])=>{
    legend.append(el('span',label,{className:'week-calendar-key week-calendar-key-'+kind}));
  });
  const timetable = el('div',null,{className:'week-timetable'});
  const summary = el('p',null,{className:'week-calendar-summary'});
  summary.setAttribute('role','status');summary.setAttribute('aria-live','polite');
  const grid = el('div',null,{className:'week-calendar-grid',role:'list'});
  const editor = el('section',null,{className:'schedule-editor'});
  editor.hidden = role !== 'teacher';
  const notes = el('div',null,{className:'week-calendar-notes'});
  const refreshButton = button('일정 새로 고침',()=>{load();},true);
  const monthView = teacherCal ? el('div',null,{className:'tcal-month-view'}) : null;
  const monthGrid = teacherCal ? el('div',null,{className:'tcal-month-host'}) : null;
  const side = teacherCal ? el('section',null,{className:'tcal-side'}) : null;
  const yearView = teacherCal ? el('div',null,{className:'tcal-year-view'}) : null;
  if (teacherCal) {
    monthView.hidden = true;
    yearView.hidden = true;
    add(monthView,monthGrid,side);
    add(box,intro,scope,buildCalSwitch(),controls,legend,timetable,summary,grid,monthView,yearView,editor,notes,refreshButton);
  } else add(box,intro,scope,controls,legend,timetable,summary,grid,editor,notes,refreshButton);

  function parseSchedule(value) {
    return weeklyCalendarDate(value);
  }
  function classNameFor(id) {
    const room = (Array.isArray(classes) ? classes : []).find(candidate => candidate.id === id);
    return room?.name || '';
  }
  function assignmentStatusLabel(value) {
    if (value === 'scheduled') return '배포 예정';
    if (value === 'draft') return '초안';
    return assignmentStatus(value);
  }
  function generalTaskStatusLabel(task) {
    if (role === 'teacher') {
      return {draft:'초안',published:'배포됨',archived:'보관'}[task.status] || (task.status ? statusText(task.status) : '');
    }
    const record = task.record || {};
    return {assigned:'미완료',completed:'제출 완료',verified:'확인 완료',needs_revision:'보완 요청',exempted:'면제',cancelled:'취소'}[record.status] || (record.status ? statusText(record.status) : '');
  }
  function announcementStatusLabel(announcement) {
    if (role === 'teacher') return '게시';
    const read = announcement.read_status || {};
    if (read.acknowledged && !read.needs_recheck) return '확인 완료';
    return read.acknowledged ? '다시 확인 필요' : '확인 필요';
  }
  function scheduleKindLabel(kind) {
    return {timetable:'시간표',game:'게임 일정',inquiry:'탐구 일정',activity:'활동 일정',academic:'학사 일정'}[kind] || '일정';
  }
  function scheduleAcademicLabel(type) {
    return {vacation:'방학',closure:'재량휴업일',anniversary:'개교기념일',term_start:'학기 시작',term_end:'학기 끝',other:'기타'}[type] || '학사 일정';
  }
  function scheduleClassList() {
    const seen = new Set();
    const list = [];
    [...(Array.isArray(classes) ? classes : []), ...(Array.isArray(scheduleClasses) ? scheduleClasses : [])]
      .forEach(room => {
        if (!room || !room.id || seen.has(room.id)) return;
        seen.add(room.id);
        list.push({id:room.id,name:room.name || room.id});
      });
    return list;
  }
  const editorHeading = el('h3','시간표·활동 일정 등록');
  const editorHelp = el('p','시간표는 요일·교시가 매주 반복됩니다. 게임·탐구·활동 일정은 실제 날짜와 시각을 입력해야 저장됩니다. 저장하지 않은 값은 미정으로 남습니다.',{className:'week-calendar-note'});
  add(editor,editorHeading,editorHelp);
  const editorClass = field(editor,'학급','schedule_class_id','','select');
  const editorKind = field(editor,'종류','schedule_kind','','select');
  [['timetable','시간표'],['game','게임 일정'],['inquiry','탐구 일정'],['activity','활동 일정']]
    .concat(teacherCal ? [['academic','학사 일정']] : [])
    .forEach(([value,label]) => option(editorKind,value,label));
  const editorName = field(editor,'제목·과목','schedule_title');
  const timetableFields = el('div',null,{className:'schedule-fields'});
  const editorWeekday = field(timetableFields,'요일','schedule_weekday','','select');
  ['월요일','화요일','수요일','목요일','금요일','토요일','일요일']
    .forEach((label,index) => option(editorWeekday,String(index + 1),label));
  const editorPeriod = field(timetableFields,'교시','schedule_period','1','number');
  editorPeriod.min = '1'; editorPeriod.max = '12';
  const editorStartTime = field(timetableFields,'시작 시각','schedule_start_time','','time');
  const editorEndTime = field(timetableFields,'종료 시각','schedule_end_time','','time');
  const datedFields = el('div',null,{className:'schedule-fields'});
  const editorStartsAt = field(datedFields,'날짜·시작 시각','schedule_starts_at','','datetime-local');
  const editorEndsAt = field(datedFields,'날짜·종료 시각(선택)','schedule_ends_at','','datetime-local');
  const editorActivity = field(datedFields,'연결 활동 ID(선택)','schedule_activity_id');
  // CALHOLI: school-calendar days are date-only (vacation, closure, anniversary, term start/end).
  const academicFields = el('div',null,{className:'schedule-fields'});
  const editorAcademicType = field(academicFields,'세부 종류','schedule_academic_type','','select');
  [['vacation','방학'],['closure','재량휴업일'],['anniversary','개교기념일'],['term_start','학기 시작'],['term_end','학기 끝'],['other','기타']]
    .forEach(([value,label]) => option(editorAcademicType,value,label));
  const editorStartsOn = field(academicFields,'시작 날짜','schedule_starts_on','','date');
  const editorEndsOn = field(academicFields,'끝 날짜(비우면 시작 날짜와 같음)','schedule_ends_on','','date');
  const allClassesBox = el('div',null,{className:'schedule-all-classes'});
  const editorAllClasses = field(allClassesBox,'내 학급 모두에 넣기','schedule_all_classes',false,'checkbox');
  editorAllClasses.checked = false;
  add(academicFields,allClassesBox);
  // MENU-M12: the class's school year and term are set in the student list, not here.
  if(isCloudMode()){
    const termLink = el('div',null,{className:'schedule-term-link'});
    termLink.append(el('p','학급의 학년도·학기(1학기/2학기)는 우리 반 → 학생 명단·로그인에서 따로 정합니다.',{className:'utility-help'}),
      el('p','여기에 학기 날짜를 넣어도 저절로 바뀌지 않습니다.',{className:'utility-help'}),
      button('학생 명단·로그인 열기',()=>render('classes'),true));
    academicFields.append(termLink);
  }
  add(editor,timetableFields,datedFields,academicFields);
  const editorNotes = field(editor,'메모(선택)','schedule_notes','','textarea');
  const editorActions = el('div',null,{className:'schedule-editor-actions'});
  const saveScheduleButton = button('일정 저장',() => saveSchedule(), true);
  const cancelScheduleButton = button('입력 취소',() => resetScheduleEditor(), true);
  const deleteScheduleButton = button('이 일정 삭제',() => deleteSchedule(), true);
  add(editorActions,saveScheduleButton,cancelScheduleButton,deleteScheduleButton);
  add(editor,editorActions);
  if (role !== 'teacher') editor.replaceChildren();

  function refreshScheduleClassOptions() {
    const current = editorClass.value;
    editorClass.replaceChildren();
    const list = scheduleClassList();
    if (!list.length) option(editorClass,'','접근 가능한 학급 없음');
    list.forEach(room => option(editorClass,room.id,room.name));
    editorClass.value = list.some(room => room.id === current) ? current : (list[0]?.id || '');
  }
  function syncScheduleFields() {
    const isTimetable = editorKind.value === 'timetable';
    const isAcademic = editorKind.value === 'academic';
    timetableFields.hidden = !isTimetable;
    datedFields.hidden = isTimetable || isAcademic;
    academicFields.hidden = !isAcademic;
    allClassesBox.hidden = !isAcademic || !!editingScheduleId;
    deleteScheduleButton.hidden = !editingScheduleId;
  }
  function resetScheduleEditor() {
    editingScheduleId = null;
    editorHeading.textContent = '시간표·활동 일정 등록';
    refreshScheduleClassOptions();
    editorKind.value = 'timetable';
    editorName.value = '';
    editorWeekday.value = '1';
    editorPeriod.value = '1';
    editorStartTime.value = '';
    editorEndTime.value = '';
    editorStartsAt.value = '';
    editorEndsAt.value = '';
    editorActivity.value = '';
    editorAcademicType.value = 'vacation';
    editorStartsOn.value = '';
    editorEndsOn.value = '';
    editorAllClasses.checked = false;
    editorNotes.value = '';
    syncScheduleFields();
  }
  function openScheduleEditor(entry) {
    if (role !== 'teacher') return;
    editingScheduleId = entry?.id || null;
    editorHeading.textContent = entry ? scheduleKindLabel(entry.kind) + ' 수정' : '시간표·활동 일정 등록';
    refreshScheduleClassOptions();
    editorClass.value = entry?.class_id || editorClass.value;
    editorKind.value = entry?.kind || 'timetable';
    editorName.value = entry?.title || '';
    editorWeekday.value = String(entry?.weekday || 1);
    editorPeriod.value = String(entry?.period || 1);
    editorStartTime.value = entry?.start_time || '';
    editorEndTime.value = entry?.end_time || '';
    editorStartsAt.value = scheduleLocalInput(entry?.starts_at);
    editorEndsAt.value = scheduleLocalInput(entry?.ends_at);
    editorActivity.value = entry?.activity_id || '';
    editorAcademicType.value = entry?.academic_type || 'vacation';
    editorStartsOn.value = entry?.starts_on || '';
    editorEndsOn.value = entry?.ends_on && entry.ends_on !== entry.starts_on ? entry.ends_on : '';
    editorAllClasses.checked = false;
    editorNotes.value = entry?.notes || '';
    syncScheduleFields();
    editor.hidden = false;
    editor.scrollIntoView?.({behavior:'smooth',block:'nearest'});
  }
  async function saveSchedule() {
    const kind = editorKind.value;
    const payload = {
      class_id:editorClass.value, kind,
      title:editorName.value.trim(), notes:editorNotes.value,
    };
    if (!payload.class_id) { notice('학급을 선택해 주세요.',true); return; }
    if (kind === 'academic' && !payload.title) payload.title = scheduleAcademicLabel(editorAcademicType.value);
    if (!payload.title) { notice('제목·과목을 입력해 주세요.',true); return; }
    if (editingScheduleId) payload.id = editingScheduleId;
    if (kind === 'academic') {
      const startsOn = editorStartsOn.value;
      const endsOn = editorEndsOn.value || startsOn;
      if (!startsOn) { notice('시작 날짜를 입력해 주세요.',true); return; }
      const first = teacherCal ? teacherCal.parseDayKey(startsOn) : null;
      const last = teacherCal ? teacherCal.parseDayKey(endsOn) : null;
      if (!first || !last) { notice('시작 날짜와 끝 날짜를 확인해 주세요.',true); return; }
      if (last.getTime() < first.getTime()) { notice('끝 날짜는 시작 날짜와 같거나 이후여야 합니다.',true); return; }
      if (Math.round((Date.UTC(last.getFullYear(),last.getMonth(),last.getDate()) - Date.UTC(first.getFullYear(),first.getMonth(),first.getDate())) / 86400000) + 1 > 120) {
        notice('학사 일정은 최대 120일까지 넣을 수 있습니다.',true); return;
      }
      payload.academic_type = editorAcademicType.value;
      payload.starts_on = startsOn;
      payload.ends_on = endsOn;
      if (!editingScheduleId && editorAllClasses.checked) {
        const rooms = scheduleClassList();
        const failed = [];
        let saved = 0;
        for (const room of rooms) {
          try { await api('schedule-save',{...payload,class_id:room.id}); saved += 1; }
          catch (error) { failed.push(room.name); }
        }
        cancelScheduleButton.dataset.busy = 'false';
        resetScheduleEditor();
        await load();
        notice(failed.length
          ? '학사 일정을 ' + saved + '개 학급에 저장했습니다. 저장하지 못한 학급: ' + failed.join(', ')
          : '학사 일정을 ' + saved + '개 학급에 저장했습니다.',failed.length > 0);
        return;
      }
    } else if (kind === 'timetable') {
      payload.weekday = Number(editorWeekday.value);
      payload.period = Number(editorPeriod.value);
      if (editorStartTime.value) payload.start_time = editorStartTime.value;
      if (editorEndTime.value) payload.end_time = editorEndTime.value;
    } else {
      if (!editorStartsAt.value) { notice('날짜와 시작 시각을 입력해 주세요.',true); return; }
      const startsAt = new Date(editorStartsAt.value);
      if (!Number.isFinite(startsAt.getTime())) { notice('날짜와 시작 시각을 확인해 주세요.',true); return; }
      payload.starts_at = startsAt.toISOString();
      if (editorEndsAt.value) {
        const endsAt = new Date(editorEndsAt.value);
        if (!Number.isFinite(endsAt.getTime())) { notice('종료 시각을 확인해 주세요.',true); return; }
        payload.ends_at = endsAt.toISOString();
      }
      if (editorActivity.value.trim()) payload.activity_id = editorActivity.value.trim();
    }
    await api('schedule-save',payload);
    cancelScheduleButton.dataset.busy = 'false';
    resetScheduleEditor();
    await load();
  }
  async function deleteSchedule() {
    if (!editingScheduleId) return;
    if (!await appConfirm('이 일정을 삭제할까요? 과제·게임·탐구 자료 자체는 삭제되지 않습니다.',{okLabel:'삭제',danger:true})) return;
    await api('schedule-delete',{class_id:editorClass.value,id:editingScheduleId});
    resetScheduleEditor();
    await load();
  }
  editorKind.onchange = syncScheduleFields;
  syncScheduleFields();
  function scheduleLocalInput(value) {
    if (!value) return '';
    const date = new Date(value);
    if (!Number.isFinite(date.getTime())) return '';
    const pad = number => String(number).padStart(2,'0');
    return date.getFullYear() + '-' + pad(date.getMonth() + 1) + '-' + pad(date.getDate())
      + 'T' + pad(date.getHours()) + ':' + pad(date.getMinutes());
  }
  function renderTimetable() {
    timetable.replaceChildren();
    const heading = el('h3','주간 시간표');
    if (loading) {
      add(timetable,heading,el('p','시간표를 불러오는 중입니다.',{className:'week-calendar-note'}));
      return;
    }
    const slots = scheduleEntries.filter(entry => entry.kind === 'timetable');
    const note = el('p',slots.length
      ? '요일·교시가 같은 시간표는 매주 반복 표시됩니다.'
      : '저장된 시간표가 없습니다. 빈 시간표를 임의로 만들지 않았습니다.',{className:'week-calendar-note'});
    if (!slots.length) { add(timetable,heading,note); return; }
    const weekdays = [1,2,3,4,5,6,7].filter(day => day <= 5 || slots.some(slot => slot.weekday === day));
    const maxPeriod = Math.max(1,...slots.map(slot => Number(slot.period) || 1));
    const table = el('table',null,{className:'week-timetable-table'});
    const head = el('thead'), headRow = el('tr');
    headRow.append(el('th','교시'));
    weekdays.forEach(day => headRow.append(el('th',['월','화','수','목','금','토','일'][day - 1] + '요일')));
    head.append(headRow); table.append(head);
    const body = el('tbody');
    for (let period = 1; period <= maxPeriod; period += 1) {
      const row = el('tr');
      row.append(el('th',period + '교시'));
      weekdays.forEach(day => {
        const slot = slots.find(item => Number(item.weekday) === day && Number(item.period) === period);
        const cell = el('td');
        if (slot) {
          const label = el('span',slot.title,{className:'week-timetable-title'});
          const time = el('span',[slot.start_time,slot.end_time].filter(Boolean).join('–') || '시간 미정',{className:'week-timetable-time'});
          const className = classNameFor(slot.class_id);
          const meta = el('span',className || '',{className:'week-timetable-class'});
          if (role === 'teacher') {
            const edit = button('수정',() => openScheduleEditor(slot), true);
            edit.className = 'week-timetable-edit';
            add(cell,label,time,meta,edit);
          } else add(cell,label,time,meta);
        } else cell.append(el('span','—',{className:'week-timetable-empty'}));
        row.append(cell);
      });
      body.append(row);
    }
    table.append(body);
    add(timetable,heading,note,table);
  }
  function addEvent(list, event) {
    const when = parseSchedule(event.when);
    if (!when) return false;
    list.push({...event, when});
    return true;
  }
  function buildEvents(assignments, tasks, announcements, schedules) {
    const rows = [];
    const missingCount = {assignments: 0, tasks: 0, announcements: 0, schedules: 0};
    (Array.isArray(assignments) ? assignments : []).forEach(assignment => {
      let scheduled = 0;
      const common = {
        keyPrefix: 'assignment:' + assignment.id,
        title: assignment.title || '이름 없는 과제',
        classId: assignment.class_id || '',
        className: classNameFor(assignment.class_id),
        status: assignmentStatusLabel(assignment.state),
        assignmentId: assignment.id,
        open: role === 'teacher'
          ? () => render('assignments')
          : () => studentAnswer($('workspace'), assignment.id),
        actionLabel: '과제 열기',
      };
      if (addEvent(rows,{...common,kind:'assignment-start',sourceLabel:'과제 시작',when:assignment.starts_at})) scheduled += 1;
      if (addEvent(rows,{...common,kind:'assignment-due',sourceLabel:'과제 마감',when:assignment.due_at})) scheduled += 1;
      if (!scheduled) missingCount.assignments += 1;
    });
    (Array.isArray(tasks) ? tasks : []).forEach(task => {
      if (!addEvent(rows,{
        kind:'task-due',sourceLabel:'일반 과제 마감',when:task.due_at,
        title:task.title || '일반 과제',classId:task.class_id || '',
        className:classNameFor(task.class_id),status:generalTaskStatusLabel(task),taskId:task.id,
        open:role === 'teacher' ? () => openAssignmentTab('general')
          : () => openUtilityPanel('tasks','내 기록·설정','내 할 일·알림장'),
        actionLabel:'과제 목록 열기',
      })) missingCount.tasks += 1;
    });
    (Array.isArray(announcements) ? announcements : []).forEach(announcement => {
      if (announcement.status && announcement.status !== 'published') return;
      const when = announcement.published_at;
      if (!when) { missingCount.announcements += 1; return; }
      addEvent(rows,{
        kind:'announcement',sourceLabel:'알림장 게시',when,
        title:announcement.title || '학급 알림',classId:announcement.class_id || '',
        className:classNameFor(announcement.class_id),status:announcementStatusLabel(announcement),
        announcementId:announcement.id,
        open:role === 'teacher' ? () => render('notices')
          : () => openUtilityPanel('tasks','내 기록·설정','내 할 일·알림장'),
        actionLabel:'알림장 열기',
      });
    });
    (Array.isArray(schedules) ? schedules : []).forEach(entry => {
      if (!entry || entry.kind === 'timetable') return;
      if (entry.kind === 'academic') {
        // CALHOLI: school-calendar days belong to the teacher calendar only; drawn as bands, not cards.
        if (role !== 'teacher' || !teacherCal) return;
        const first = teacherCal.parseDayKey(entry.starts_on);
        const last = teacherCal.parseDayKey(entry.ends_on || entry.starts_on);
        if (!first || !last || last.getTime() < first.getTime()) { missingCount.schedules += 1; return; }
        const range = teacherCal.spanRange({start:first,end:last});
        rows.push({
          keyPrefix:'schedule:' + entry.id,
          kind:'academic-' + (entry.academic_type || 'other'),
          sourceLabel:'학사 일정',when:first,spanStart:first,spanEnd:last,
          title:entry.title || scheduleAcademicLabel(entry.academic_type),
          classId:entry.class_id || '',className:entry.class_name || classNameFor(entry.class_id),
          status:scheduleAcademicLabel(entry.academic_type) + ' · ' + range,
          scheduleId:entry.id,open:() => openScheduleEditor(entry),actionLabel:'일정 수정',
        });
        return;
      }
      if (!addEvent(rows,{
        keyPrefix:'schedule:' + entry.id,
        kind:'schedule-' + entry.kind,sourceLabel:scheduleKindLabel(entry.kind),
        when:entry.starts_at,title:entry.title || scheduleKindLabel(entry.kind),
        classId:entry.class_id || '',className:entry.class_name || classNameFor(entry.class_id),
        status:entry.activity_id ? '활동 연결됨' : '활동 연결 미정',
        scheduleId:entry.id,
        open:role === 'teacher' ? () => openScheduleEditor(entry)
          : () => notice(entry.title + ' · ' + scheduleKindLabel(entry.kind)
              + (entry.starts_at ? ' · ' + weeklyCalendarTime(weeklyCalendarDate(entry.starts_at)) : '')),
        actionLabel:role === 'teacher' ? '일정 수정' : '일정 확인',
      })) missingCount.schedules += 1;
    });
    rows.sort((left,right) => left.when - right.when || String(left.title).localeCompare(String(right.title)));
    return {rows, missingCount};
  }
  async function loadClassScoped(action) {
    const rooms = Array.isArray(classes) ? classes : [];
    const results = await Promise.allSettled(rooms.map(room => api(action + '?class_id=' + encodeURIComponent(room.id))));
    const rows = [], failed = [];
    results.forEach((result,index) => {
      if (result.status === 'fulfilled' && Array.isArray(result.value)) {
        rows.push(...result.value.map(row => ({...row,class_id:row.class_id || rooms[index]?.id || ''})));
      } else {
        failed.push(rooms[index]?.name || '학급');
      }
    });
    return {rows,failed};
  }
  async function load() {
    if (stopped) return;
    loading = true;
    errors = [];
    renderView();
    const assignmentPromise = api('assignments').then(withProblemTitles);
    const taskPromise = role === 'teacher' ? loadClassScoped('general-tasks') : api('general-tasks');
    const announcementPromise = role === 'teacher' ? loadClassScoped('announcements') : api('announcements');
    const schedulePromise = api('schedules');
    const holidayPromise = teacherCal ? teacherCal.loadHolidays() : Promise.resolve(null);
    const [assignmentResult,taskResult,announcementResult,scheduleResult,holidayResult] = await Promise.allSettled([
      assignmentPromise,taskPromise,announcementPromise,schedulePromise,holidayPromise]);
    if (stopped) return;
    if (teacherCal && holidayResult.status === 'fulfilled' && holidayResult.value) {
      holidayData = holidayResult.value;
      holidays = teacherCal.holidayMap(holidayData);
    }
    if (assignmentResult.status === 'rejected') {
      errors.push('과제 일정을 불러오지 못했습니다: ' + (assignmentResult.reason?.message || '알 수 없는 오류'));
    }
    let taskRows = [];
    if (taskResult.status === 'fulfilled') {
      if (role === 'teacher') {
        taskRows = taskResult.value.rows;
        if (taskResult.value.failed.length) errors.push('일반 과제 일정 일부를 불러오지 못했습니다: ' + taskResult.value.failed.join(', '));
      } else taskRows = Array.isArray(taskResult.value) ? taskResult.value : [];
    } else {
      errors.push('일반 과제 일정을 불러오지 못했습니다: ' + (taskResult.reason?.message || '알 수 없는 오류'));
    }
    let announcementRows = [];
    if (announcementResult.status === 'fulfilled') {
      if (role === 'teacher') {
        announcementRows = announcementResult.value.rows;
        if (announcementResult.value.failed.length) errors.push('알림장 일부를 불러오지 못했습니다: ' + announcementResult.value.failed.join(', '));
      } else announcementRows = Array.isArray(announcementResult.value) ? announcementResult.value : [];
    } else {
      errors.push('알림장 일정을 불러오지 못했습니다: ' + (announcementResult.reason?.message || '알 수 없는 오류'));
    }
    const assignments = assignmentResult.status === 'fulfilled' && Array.isArray(assignmentResult.value)
      ? assignmentResult.value : [];
    if (scheduleResult.status === 'fulfilled') {
      scheduleEntries = Array.isArray(scheduleResult.value?.entries) ? scheduleResult.value.entries : [];
      scheduleClasses = Array.isArray(scheduleResult.value?.classes) ? scheduleResult.value.classes : [];
      if (role === 'teacher') refreshScheduleClassOptions();
    } else {
      scheduleEntries = [];
      scheduleClasses = [];
      errors.push('시간표·활동 일정을 불러오지 못했습니다: ' + (scheduleResult.reason?.message || '알 수 없는 오류'));
    }
    const built = buildEvents(assignments,taskRows,announcementRows,scheduleEntries);
    events = built.rows;
    missing = built.missingCount;
    loading = false;
    renderView();
  }
  // School-calendar spans are not cards: counts, day lists and the week list use these.
  function plainEvents() { return events.filter(event => !event.spanStart); }
  function dayTagsFor(day) {
    const tags = [];
    const holiday = holidays.get(weeklyCalendarDayKey(day));
    if (holiday) tags.push({text:holiday.name,kind:'holiday',label:'공휴일 ' + holiday.name});
    if (teacherCal) teacherCal.spansOnDay(teacherCal.academicSpans(events),day).forEach(span => tags.push({text:span.title,kind:'academic',label:'학사 일정 ' + span.title}));
    return tags;
  }
  function eventCard(event) {
    const item = el('article',null,{className:'week-event week-event-'+event.kind});
    item.dataset.eventKind = event.kind;
    item.dataset.eventId = event.keyPrefix;
    const head = el('div',null,{className:'week-event-head'});
    const time = el('time',weeklyCalendarTime(event.when),{dateTime:event.when.toISOString()});
    head.append(time,el('span',event.sourceLabel,{className:'week-event-source'}));
    const title = el('h4',event.title,{className:'week-event-title'});
    const meta = el('p',null,{className:'week-event-meta'});
    const metaParts = [event.status];
    if (event.className) metaParts.push(event.className);
    meta.textContent = metaParts.filter(Boolean).join(' · ');
    const open = button(event.actionLabel,event.open,true);
    open.className = 'week-event-open';
    add(item,head,title,meta,open);
    return item;
  }
  function saveCalView(value) {
    try { localStorage.setItem(CAL_VIEW_KEY,value); } catch (error) { /* the view just is not remembered */ }
  }
  function buildCalSwitch() {
    const wrap = el('div',null,{className:'tcal-switch'});
    wrap.setAttribute('role','radiogroup');
    wrap.setAttribute('aria-label','달력 보기');
    const values = ['week','month','year'];
    calItems = [['week','주'],['month','월'],['year','년']].map(([value,label]) => {
      const item = button(label,() => setView(value),true);
      item.className = 'tcal-switch-button';
      item.setAttribute('role','radio');
      item.dataset.view = value;
      return item;
    });
    wrap.onkeydown = event => {
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
      if (event.preventDefault) event.preventDefault();
      const index = values.indexOf(calView);
      const target = (index + (event.key === 'ArrowRight' ? 1 : 2)) % 3;
      setView(values[target]);
      calItems[target].focus();
    };
    add(wrap,...calItems);
    return wrap;
  }
  function weekOffsetFor(day) {
    const base = weeklyCalendarWeekStart(new Date());
    return Math.round((weeklyCalendarWeekStart(day).getTime() - base.getTime()) / 604800000);
  }
  function fadeIn() {
    [timetable,grid,monthView,yearView].forEach(node => {
      if (!node || node.hidden) return;
      node.classList.remove('tcal-fade');
      void node.offsetWidth;
      node.classList.add('tcal-fade');
    });
  }
  function setView(next) {
    if (!teacherCal || next === calView) return;
    const now = new Date();
    if (calView === 'week') {
      // Week to month or year: the month of today while this week is shown, otherwise the month that
      // holds the Monday of the week being viewed (for the year, that month sits in the school year shown).
      if (weekOffset === 0) {
        cursor = new Date(now.getFullYear(),now.getMonth(),1);
      } else {
        const monday = weeklyCalendarWeekStart(now);
        monday.setDate(monday.getDate() + weekOffset * 7);
        cursor = new Date(monday.getFullYear(),monday.getMonth(),1);
      }
      selectedDay = null;
      selectedBar = '';
    } else if (next === 'year') {
      // Month to year: the school year that holds the month being viewed (cursor already is that month).
      selectedDay = null;
      selectedBar = '';
    } else if (calView === 'year' && next === 'month') {
      // Year to month through the switch: the month of the cursor.
      selectedDay = null;
      selectedBar = '';
    } else if (next === 'week') {
      // Back to the week of the picked day (else the 1st, or today for this month).
      const inCursorMonth = selectedDay && selectedDay.getFullYear() === cursor.getFullYear() && selectedDay.getMonth() === cursor.getMonth();
      const thisMonth = cursor.getFullYear() === now.getFullYear() && cursor.getMonth() === now.getMonth();
      weekOffset = weekOffsetFor(inCursorMonth ? selectedDay : (thisMonth ? now : new Date(cursor.getFullYear(),cursor.getMonth(),1)));
    }
    calView = next;
    saveCalView(next);
    renderView();
    fadeIn();
  }
  function moveMonth(step) {
    const base = step === 0 ? new Date() : cursor;
    cursor = new Date(base.getFullYear(),base.getMonth() + step,1);
    selectedDay = null;
    selectedBar = '';
    renderView();
  }
  function moveYear(step) {
    // The cursor always stays a month of the school year on screen, so one year is exactly 12 months.
    const now = new Date();
    cursor = step === 0 ? new Date(now.getFullYear(),now.getMonth(),1) : new Date(cursor.getFullYear() + step,cursor.getMonth(),1);
    selectedDay = null;
    selectedBar = '';
    renderView();
  }
  function openMonthOf(year,month,day) {
    cursor = new Date(year,month,1);
    selectedDay = day ? new Date(day.getFullYear(),day.getMonth(),day.getDate()) : null;
    selectedBar = '';
    focusKey = day ? weeklyCalendarDayKey(day) : '';
    calView = 'month';
    saveCalView('month');
    renderView();
    fadeIn();
  }
  function openWeekOf(day) {
    weekOffset = weekOffsetFor(day);
    calView = 'week';
    saveCalView('week');
    renderView();
    fadeIn();
  }
  function renderView() {
    if (stopped) return;
    if (!teacherCal) { renderWeek(); return; }
    const isWeek = calView === 'week';
    const isMonth = calView === 'month';
    const isYear = calView === 'year';
    controls.hidden = false;
    summary.hidden = false;
    timetable.hidden = !isWeek;
    grid.hidden = !isWeek;
    monthView.hidden = !isMonth;
    yearView.hidden = !isYear;
    if (!isYear) yearView.replaceChildren();
    previous.textContent = isYear ? '이전 학년도' : isMonth ? '이전 달' : '이전 주';
    today.textContent = isYear ? '이번 학년도' : isMonth ? '이번 달' : '이번 주';
    next.textContent = isYear ? '다음 학년도' : isMonth ? '다음 달' : '다음 주';
    calItems.forEach(item => {
      const on = item.dataset.view === calView;
      item.setAttribute('aria-checked',on ? 'true' : 'false');
      item.setAttribute('tabindex',on ? '0' : '-1');
    });
    if (isWeek) renderWeek();
    else if (isMonth) renderMonthView();
    else renderYearView();
  }
  function renderMonthView() {
    const year = cursor.getFullYear(), month = cursor.getMonth();
    if (!selectedDay) {
      const now = new Date();
      selectedDay = now.getFullYear() === year && now.getMonth() === month ? new Date(now.getFullYear(),now.getMonth(),now.getDate()) : new Date(year,month,1);
    }
    range.textContent = year + '년 ' + (month + 1) + '월';
    const from = new Date(year,month,1).getTime(), to = new Date(year,month + 1,1).getTime();
    const monthEvents = plainEvents().filter(event => event.when.getTime() >= from && event.when.getTime() < to);
    const countOf = kind => monthEvents.filter(event => event.kind === kind).length;
    summary.textContent = loading
      ? '저장된 일정을 확인하는 중입니다.'
      : '이번 달 저장된 일정 ' + monthEvents.length + '개 · 과제 시작 ' + countOf('assignment-start') + ' · 과제 마감 ' + countOf('assignment-due')
        + ' · 일반 과제 마감 ' + countOf('task-due') + ' · 알림장 ' + countOf('announcement')
        + ' · 게임 일정 ' + countOf('schedule-game') + ' · 탐구 일정 ' + countOf('schedule-inquiry')
        + ' · 활동 일정 ' + countOf('schedule-activity') + ' · 주간 시간표 ' + scheduleEntries.filter(entry => entry.kind === 'timetable').length + '칸';
    teacherCal.renderMonth(monthGrid,{
      year, month, events: loading ? [] : events, holidays, today: new Date(),
      selectedKey: weeklyCalendarDayKey(selectedDay), focusKey, el,
      onSelectDay: day => {
        selectedDay = new Date(day.getFullYear(),day.getMonth(),day.getDate());
        selectedBar = '';
        cursor = new Date(selectedDay.getFullYear(),selectedDay.getMonth(),1);
        focusKey = weeklyCalendarDayKey(selectedDay);
        renderView();
      },
      onOpenBar: bar => {
        selectedDay = new Date(bar.start.getTime());
        selectedBar = bar.key;
        focusKey = '';
        renderView();
      },
      onMoveMonth: day => {
        selectedDay = new Date(day.getFullYear(),day.getMonth(),day.getDate());
        selectedBar = '';
        cursor = new Date(selectedDay.getFullYear(),selectedDay.getMonth(),1);
        focusKey = weeklyCalendarDayKey(selectedDay);
        renderView();
      },
    });
    focusKey = '';
    renderSide();
    renderMonthNotes();
  }
  function renderYearView() {
    const schoolYear = teacherCal.schoolYearOf(cursor);
    range.textContent = schoolYear + '학년도 (' + schoolYear + '년 3월 – ' + (schoolYear + 1) + '년 2월)';
    const from = new Date(schoolYear,2,1).getTime(), to = new Date(schoolYear + 1,2,1).getTime();
    const yearEvents = plainEvents().filter(event => event.when.getTime() >= from && event.when.getTime() < to);
    const countOf = kind => yearEvents.filter(event => event.kind === kind).length;
    summary.textContent = loading
      ? '저장된 일정을 확인하는 중입니다.'
      : '이번 학년도 저장된 일정 ' + yearEvents.length + '개 · 과제 시작 ' + countOf('assignment-start') + ' · 과제 마감 ' + countOf('assignment-due')
        + ' · 일반 과제 마감 ' + countOf('task-due') + ' · 알림장 ' + countOf('announcement')
        + ' · 게임 일정 ' + countOf('schedule-game') + ' · 탐구 일정 ' + countOf('schedule-inquiry')
        + ' · 활동 일정 ' + countOf('schedule-activity') + ' · 주간 시간표 ' + scheduleEntries.filter(entry => entry.kind === 'timetable').length + '칸';
    teacherCal.renderYear(yearView,{
      schoolYear, events: loading ? [] : events, holidays, holidayData: loading ? null : holidayData, today: new Date(), focusKey, el,
      onOpenMonth: (year,month) => openMonthOf(year,month,null),
      onOpenDay: day => openMonthOf(day.getFullYear(),day.getMonth(),day),
      onMoveYear: (step,day) => {
        // Keyboard past the first or last day, or Page Up/Down: the neighbouring school year, same day in focus.
        cursor = new Date(cursor.getFullYear() + step,cursor.getMonth(),1);
        selectedDay = null;
        selectedBar = '';
        focusKey = weeklyCalendarDayKey(day);
        renderView();
      },
    });
    focusKey = '';
    renderMonthNotes();
  }
  function renderMonthNotes() {
    notes.replaceChildren();
    if (loading) return;
    if (errors.length) {
      const warning = el('div',null,{className:'week-calendar-warning'});
      warning.setAttribute('role','alert');
      warning.append(el('strong','일부 일정을 불러오지 못했습니다.'));
      errors.forEach(message => warning.append(el('p',message)));
      warning.append(button('다시 시도',()=>load(),true));
      notes.append(warning);
    }
    const missingParts = [];
    if (missing.assignments) missingParts.push('과제 ' + missing.assignments + '개');
    if (missing.tasks) missingParts.push('일반 과제 ' + missing.tasks + '개');
    if (missing.announcements) missingParts.push('알림장 ' + missing.announcements + '개');
    if (missing.schedules) missingParts.push('활동 일정 ' + missing.schedules + '개');
    if (missingParts.length) {
      notes.append(el('p','시작·마감·게시 시각이 저장되지 않은 항목은 달력에 배치하지 않았습니다: ' + missingParts.join(', ') + '.',{className:'week-calendar-note'}));
    }
  }
  function renderSide() {
    side.replaceChildren();
    if (!selectedDay) return;
    const key = weeklyCalendarDayKey(selectedDay);
    const dayNames = ['일','월','화','수','목','금','토'];
    const head = el('div',null,{className:'tcal-side-head'});
    head.append(
      el('h3',(selectedDay.getMonth() + 1) + '월 ' + selectedDay.getDate() + '일 (' + dayNames[selectedDay.getDay()] + ')',{className:'tcal-side-title'}),
      button('이 주 보기',() => openWeekOf(selectedDay),true));
    side.append(head);
    const label = date => (date.getMonth() + 1) + '월 ' + date.getDate() + '일';
    const dayMs = selectedDay.getTime();
    const covering = teacherCal.assignmentBars(events).bars
      .filter(bar => bar.start.getTime() <= dayMs && dayMs <= bar.end.getTime())
      .sort((left,right) => (right.key === selectedBar) - (left.key === selectedBar));
    covering.forEach(bar => {
      const line = el('div',null,{className:'tcal-side-bar' + (bar.key === selectedBar ? ' is-focus' : '')});
      line.append(
        el('p','과제 ' + bar.title + ' · ' + label(bar.start) + ' 시작 · ' + label(bar.end) + ' 마감',{className:'tcal-side-bar-text'}),
        button('과제 열기',bar.startEvent.open,true));
      side.append(line);
    });
    const dayEvents = loading ? [] : plainEvents().filter(event => weeklyCalendarDayKey(event.when) === key);
    // CALHOLI: the holiday and school-calendar lines come first.
    const holiday = loading ? null : holidays.get(key);
    if (holiday) side.append(el('p','공휴일 · ' + holiday.name + (holiday.substitute ? ' (대체공휴일)' : ''),{className:'tcal-side-holiday'}));
    const daySpans = loading ? [] : teacherCal.spansOnDay(teacherCal.academicSpans(events),selectedDay);
    daySpans.forEach(span => {
      const line = el('div',null,{className:'tcal-side-academic'});
      line.append(
        el('p','학사 일정 · ' + span.title + ' · ' + teacherCal.academicTypeLabel(span.type) + ' · ' + teacherCal.spanRange(span),{className:'tcal-side-bar-text'}),
        button('일정 수정',span.event.open,true));
      side.append(line);
    });
    const list = el('div',null,{className:'week-calendar-day-events'});
    if (loading) list.append(el('p','일정을 불러오는 중입니다.',{className:'week-calendar-empty'}));
    else if (!dayEvents.length && !covering.length && !holiday && !daySpans.length) list.append(el('p','저장된 일정 없음',{className:'week-calendar-empty'}));
    else dayEvents.forEach(event => list.append(eventCard(event)));
    side.append(list);
  }
  function renderWeek() {
    if (stopped) return;
    const start = weeklyCalendarWeekStart(new Date());
    start.setDate(start.getDate() + weekOffset * 7);
    range.textContent = weeklyCalendarRangeLabel(start);
    grid.replaceChildren();
    const startMs = start.getTime();
    const end = new Date(start.getFullYear(),start.getMonth(),start.getDate() + 7);
    const endMs = end.getTime();
    const weekEvents = plainEvents().filter(event => event.when.getTime() >= startMs && event.when.getTime() < endMs);
    renderTimetable();
    const todayKey = weeklyCalendarDayKey(new Date());
    const weekdayNames = ['월요일','화요일','수요일','목요일','금요일','토요일','일요일'];
    for (let index = 0; index < 7; index += 1) {
      const day = new Date(start.getFullYear(),start.getMonth(),start.getDate() + index);
      const key = weeklyCalendarDayKey(day);
      const dayBox = el('section',null,{className:'week-calendar-day',role:'listitem'});
      dayBox.dataset.date = key;
      if (key === todayKey) dayBox.classList.add('is-today');
      const heading = el('h3',null,{className:'week-calendar-day-title'});
      heading.append(el('span',weekdayNames[index]),el('span',(day.getMonth() + 1) + '/' + day.getDate(),{className:'week-calendar-day-date'}));
      const dayEvents = weekEvents.filter(event => weeklyCalendarDayKey(event.when) === key);
      const list = el('div',null,{className:'week-calendar-day-events'});
      if (loading) {
        list.append(el('p','일정을 불러오는 중입니다.',{className:'week-calendar-empty'}));
      } else if (!dayEvents.length) {
        list.append(el('p','저장된 일정 없음',{className:'week-calendar-empty'}));
      } else {
        dayEvents.forEach(event => list.append(eventCard(event)));
      }
      add(dayBox,heading);
      // CALHOLI (teacher week only): holiday and school-calendar names under the weekday heading.
      const tags = teacherCal && !loading ? dayTagsFor(day) : [];
      if (tags.length) {
        const tagBox = el('p',null,{className:'tcal-week-tags'});
        tags.forEach(tag => {
          const node = el('span',tag.text,{className:'tcal-week-tag tcal-week-tag-' + tag.kind});
          node.setAttribute('aria-label',tag.label);
          tagBox.append(node);
        });
        dayBox.append(tagBox);
      }
      dayBox.append(list);
      grid.append(dayBox);
    }
    const startCount = weekEvents.filter(event => event.kind === 'assignment-start').length;
    const dueCount = weekEvents.filter(event => event.kind === 'assignment-due').length;
    const taskCount = weekEvents.filter(event => event.kind === 'task-due').length;
    const announcementCount = weekEvents.filter(event => event.kind === 'announcement').length;
    const gameScheduleCount = weekEvents.filter(event => event.kind === 'schedule-game').length;
    const inquiryScheduleCount = weekEvents.filter(event => event.kind === 'schedule-inquiry').length;
    const activityScheduleCount = weekEvents.filter(event => event.kind === 'schedule-activity').length;
    const timetableCount = scheduleEntries.filter(entry => entry.kind === 'timetable').length;
    summary.textContent = loading
      ? '저장된 일정을 확인하는 중입니다.'
      : '이번 주 저장된 일정 ' + weekEvents.length + '개 · 과제 시작 ' + startCount + ' · 과제 마감 ' + dueCount
        + ' · 일반 과제 마감 ' + taskCount + ' · 알림장 ' + announcementCount
        + ' · 게임 일정 ' + gameScheduleCount + ' · 탐구 일정 ' + inquiryScheduleCount
        + ' · 활동 일정 ' + activityScheduleCount + ' · 주간 시간표 ' + timetableCount + '칸';
    notes.replaceChildren();
    if (!loading && errors.length) {
      const warning = el('div',null,{className:'week-calendar-warning'});
      warning.setAttribute('role','alert');
      warning.append(el('strong','일부 일정을 불러오지 못했습니다.'));
      errors.forEach(message => warning.append(el('p',message)));
      warning.append(button('다시 시도',()=>load(),true));
      notes.append(warning);
    }
    if (loading) return;
    const missingParts = [];
    if (missing.assignments) missingParts.push('과제 ' + missing.assignments + '개');
    if (missing.tasks) missingParts.push('일반 과제 ' + missing.tasks + '개');
    if (missing.announcements) missingParts.push('알림장 ' + missing.announcements + '개');
    if (missing.schedules) missingParts.push('활동 일정 ' + missing.schedules + '개');
    if (missingParts.length) {
      notes.append(el('p','시작·마감·게시 시각이 저장되지 않은 항목은 달력에 배치하지 않았습니다: ' + missingParts.join(', ') + '.',{className:'week-calendar-note'}));
    }
    if (!weekEvents.length && !errors.length) {
      notes.append(el('p',timetableCount
        ? '이번 주에 날짜가 지정된 일정은 없습니다. 위 주간 시간표만 저장되어 있습니다.'
        : '이번 주에 저장된 시작·마감·게시 일정이 없습니다. 수업 시간표나 계획을 임의로 채우지 않았습니다.',{className:'week-calendar-empty-week'}));
    }
    notes.append(el('p','시간표는 요일·교시가 매주 반복되는 학급 일정입니다. 게임·탐구 일정은 연결된 활동 ID가 없으면 활동 연결 미정으로 표시하며, 날짜가 저장되지 않은 항목은 임의로 배치하지 않습니다.',{className:'week-calendar-note'}));
  }
  renderView();
  await load();
}
async function studentAnswer(parent,id,options={}) {
  await leaveCurrentView({keepCleanup:true});
  const editorToken=id+':'+Date.now()+':'+Math.random();
  activeAnswerEditor=editorToken;
  let detail=null,fromOffline=options.offline===true;
  if(fromOffline){
    if(typeof EssayOffline==='undefined'||!EssayOffline.ready())throw Error('이 기기에서 오프라인 보관본을 열 수 없습니다. 다시 로그인해 주세요.');
    detail=await EssayOffline.getSnapshot(id);
    if(!detail)throw Error('이 과제의 오프라인 보관본이 없거나 만료되었습니다. 온라인에 연결해 다시 열어 주세요.');
  }else{
    try{detail=await api('detail?assignment_id='+id);}
    catch(error){
      const canFallback=!(error?.status&&error.status<500)&&typeof EssayOffline!=='undefined'&&EssayOffline.ready();
      if(canFallback){try{detail=await EssayOffline.getSnapshot(id);}catch{detail=null;}}
      if(!detail)throw error;
      fromOffline=true;
    }
  }
  parent.replaceChildren();
  setNavContext('내 수업','과제 풀기');
  renderPrimaryNav();
  const context=el('div',null,{className:'page-context student-context'});
  context.append(el('span',navContext.group),el('span','/',{className:'context-separator'}),el('strong',navContext.label));
  parent.append(context);
  if(fromOffline){
    const offlineBar=el('div',null,{className:'student-offline-bar'});
    const offlineText=el('p','오프라인 보관본입니다 · '+stamp(detail.savedAt)+' 저장. 온라인에 연결하면 최신 문제·마감을 다시 확인하세요. 첨부 파일·미디어·제출 이력은 보관본에 포함되지 않습니다.',{className:'muted'});
    offlineText.setAttribute('role','status');
    const deleteSnapshot=button('이 기기의 오프라인 보관본 삭제',async()=>{if(!await appConfirm('서버의 문제와 답안은 유지됩니다. 이 기기에 저장한 오프라인 보관본만 삭제할까요?',{okLabel:'삭제',danger:true}))return;await EssayOffline.removeSnapshot(id);offlineText.textContent='이 기기의 오프라인 보관본을 삭제했습니다. 서버의 문제·답안은 유지됩니다.';deleteSnapshot.disabled=true;},true);
    add(offlineBar,offlineText,deleteSnapshot);
    const offlineAttachments=Array.isArray(options.attachments)?options.attachments:[];
    if(offlineAttachments.length){
      const attachmentBox=el('div',null,{className:'student-course-attachments'});
      attachmentBox.append(el('p','문제 첨부',{className:'muted'}));
      offlineAttachments.forEach(file=>{
        if(!file.stored){attachmentBox.append(el('p','첨부 미포함 · '+(file.name||'첨부')+' · '+(file.reason||'용량 또는 다운로드 제한'),{className:'muted'}));return;}
        attachmentBox.append(button('첨부 열기 · '+(file.name||'첨부'),async()=>{
          try{
            const data=await EssayOffline.getFile(file.attachment_id,file.sha256,file.name);
            if(!data)throw Error('첨부가 기기에 없거나 만료되었습니다.');
            const url=URL.createObjectURL(new Blob([data.bytes],{type:data.mime}));
            const opened=window.open(url,'_blank','noopener');
            if(!opened)throw Error('새 창을 열 수 없습니다. 팝업 차단을 확인해 주세요.');
            setTimeout(()=>URL.revokeObjectURL(url),60000);
          }catch(error){showError(error);}
        },true));
      });
      offlineBar.append(attachmentBox);
    }
    parent.append(offlineBar);
  }else if(typeof EssayOffline!=='undefined'&&EssayOffline.ready()){
    EssayOffline.cache(detail,id).catch(()=>{});
  }
  const box=card(parent,detail.problem.title);
  const stepBar=el('div',null,{className:'student-step-bar',role:'list',ariaLabel:'학습 진행 단계'});
  const stepNodes=['1. 문제 읽기','2. 내 생각 쓰기','3. 제출 완료','4. 피드백·성찰'].map(label=>{
    const item=el('div',null,{className:'step-item',role:'listitem'});
    const match=/^(\d+)\.\s*(.*)$/.exec(label);
    if(match)item.append(el('span',match[1],{className:'step-index'}),el('span','.',{className:'step-dot'}),el('span',' '+match[2],{className:'step-label'}));
    else item.append(el('span',label,{className:'step-label'}));
    stepBar.append(item);
    return item;
  });
  let isSubmitted=['submitted','resubmission_complete'].includes(detail.answer?.submission_status);
  function updateStepBar( currentText=detail.version?.body||'' ){
    const activeStep=detail.result?4:isSubmitted?3:String(currentText).trim().length>0?2:1;
    stepNodes.forEach((node,idx)=>{
      const stepNum=idx+1;
      node.className=stepNum<activeStep?'step-item is-done':stepNum===activeStep?'step-item is-current':'step-item';
      node.ariaCurrent=stepNum===activeStep?'step':'false';
    });
  }
  updateStepBar();
  const qType=detail.problem.question_type||'essay';
  const qConfig=detail.problem.question_config||{};
  const displayBody=qType==='fill_in_blank'?(detail.problem.body||'').replace(/\[\[blank:[^\]]+\]\]/g,'(      )'):detail.problem.body;
  add(box,stepBar,el('p',detail.problem.subject+' · '+status(detail.answer?.submission_status)),el('p',displayBody));
  if(typeof renderSupportProfileBanner==='function')api('support-profile').then(sp=>renderSupportProfileBanner(box,sp)).catch(()=>{});
  if(typeof renderLearningCriteria==='function')renderLearningCriteria(box,detail.problem);
  if(detail.problem.hint){const hint=el('details');add(hint,el('summary','힌트 보기'),el('p',detail.problem.hint));box.append(hint);}
  if(typeof renderAttachments==='function')renderAttachments(box,detail.problem.attachments||[],id,detail.problem.id);
  if(typeof renderWritingScaffold==='function')renderWritingScaffold(box,detail.problem,id);
  let pendingMedia=(detail.version?.media||[]).map(m=>m.id),mediaDirty=false,voiceCard=null;
  const editable=!['submitted','resubmission_complete'].includes(detail.answer?.submission_status);
  const hasMultimodal=editable&&qType==='essay'&&(typeof renderTouchCanvas==='function'||typeof renderVoiceInputComponent==='function'||typeof renderOcrPhotoComponent==='function');
  const writePane=el('div',null,{className:'expression-pane',role:hasMultimodal?'tabpanel':undefined,hidden:qType!=='essay'});
  const drawPane=el('div',null,{className:'expression-pane',role:'tabpanel',hidden:true});
  const voicePane=el('div',null,{className:'expression-pane',role:'tabpanel',hidden:true});
  const ocrPane=el('div',null,{className:'expression-pane',role:'tabpanel',hidden:true});
  let selectTab=()=>{};
  if(hasMultimodal){
    const tabBar=el('div',null,{className:'expression-tabs',role:'tablist',ariaLabel:'답안 표현 도구 선택'});
    const tabItems=[['write','글로 쓰기',writePane]];
    if(typeof renderTouchCanvas==='function')tabItems.push(['draw','그림·손글씨',drawPane]);
    if(typeof renderVoiceInputComponent==='function')tabItems.push(['voice','말로 쓰기',voicePane]);
    if(typeof renderOcrPhotoComponent==='function')tabItems.push(['ocr','사진 찍기',ocrPane]);
    const tabButtons=tabItems.map(([key,label,pane])=>{
      const btn=button(label,()=>selectTab(key),key!=='write');
      btn.id='answer-tab-'+key;btn.role='tab';btn.ariaSelected=String(key==='write');btn.ariaControls='answer-panel-'+key;btn.tabIndex=key==='write'?0:-1;
      pane.id='answer-panel-'+key;pane.ariaLabelledby=btn.id;
      tabBar.append(btn);
      return {key,btn,pane};
    });
    selectTab=targetKey=>{
      if(targetKey!=='voice')voiceCard?.stopVoiceListening?.();
      tabButtons.forEach(({key,btn,pane})=>{
        const active=key===targetKey;
        pane.hidden=!active;
        btn.className=active?'':'secondary';
        btn.ariaSelected=String(active);
        btn.tabIndex=active?0:-1;
      });
    };
    tabButtons.forEach(({key,btn},index)=>{
      btn.onkeydown=event=>{
        let next=index;
        if(event.key==='ArrowRight')next=(index+1)%tabButtons.length;
        else if(event.key==='ArrowLeft')next=(index+tabButtons.length-1)%tabButtons.length;
        else if(event.key==='Home')next=0;
        else if(event.key==='End')next=tabButtons.length-1;
        else return;
        event.preventDefault();
        const item=tabButtons[next];
        item.btn.focus?.();
        selectTab(item.key);
      };
    });
    box.append(tabBar);
  }
  const answer=field(writePane,'내 생각을 써 보세요','body',detail.version?.body||'','textarea');answer.className='answer';
  box.append(writePane);
  if(typeof renderTouchCanvas==='function'&&editable&&qType==='essay'){
    renderTouchCanvas(drawPane,id,mid=>{if(!pendingMedia.includes(mid)){pendingMedia.push(mid);mediaDirty=true;dirty=true;}});
    box.append(drawPane);
  }
  if(typeof renderVoiceInputComponent==='function'&&editable&&qType==='essay'){
    voiceCard=renderVoiceInputComponent(voicePane,id,text=>{answer.value=(answer.value?answer.value+'\n':'')+text;dirty=true;count.textContent=answer.value.length+'자';answer.dispatchEvent(new Event('input'));selectTab('write');});
    box.append(voicePane);
  }
  if(typeof renderOcrPhotoComponent==='function'&&editable&&qType==='essay'){
    renderOcrPhotoComponent(ocrPane,id,mid=>{if(!pendingMedia.includes(mid)){pendingMedia.push(mid);mediaDirty=true;dirty=true;}});
    box.append(ocrPane);
  }
  if(detail.version?.media?.length){
    const mediaCard=card(box,'제출한 그림·미디어 답안');
    detail.version.media.forEach(m=>{
      if(m.media_type==='drawing'||m.mime_type?.startsWith('image/')){
        mediaCard.append(el('img',null,{src:'/api/essay/media-download?id='+encodeURIComponent(m.id),alt:m.metadata?.alt_text||'학생 그림 답안',style:'max-width:100%;border-radius:6px;margin:8px 0;display:block;'}));
        if(m.metadata?.alt_text)mediaCard.append(el('p','그림 설명: '+m.metadata.alt_text,{className:'muted'}));
      }
    });
  }
  let widgetPane=null;
  let currentStructured=detail.version?.structured_answer||null;
  if(!currentStructured&&detail.version?.body){
    if(qType==='true_false'){
      const b=detail.version.body.trim();
      if(b==='참 (True)'||b==='참'||b==='true')currentStructured={selected:true};
      else if(b==='거짓 (False)'||b==='거짓'||b==='false')currentStructured={selected:false};
    }else if(qType==='short_answer'){
      currentStructured={text:detail.version.body.trim()};
    }
  }
  if(!currentStructured){
    if(qType==='true_false')currentStructured={selected:null};
    else if(qType==='multiple_choice')currentStructured={selected_option_id:''};
    else if(qType==='matching')currentStructured={pairs:[]};
    else if(qType==='ordering')currentStructured={ordered_ids:(qConfig.items||[]).map(it=>it.id)};
    else if(qType==='short_answer')currentStructured={text:''};
    else if(qType==='fill_in_blank')currentStructured={blanks:{}};
  }
  function syncFromWidget(){
    if(qType==='true_false'){
      answer.value=currentStructured.selected===true?'참 (True)':currentStructured.selected===false?'거짓 (False)':'';
    }else if(qType==='multiple_choice'){
      const opt=(qConfig.options||[]).find(o=>o.id===currentStructured.selected_option_id);
      answer.value=opt?opt.text:(currentStructured.selected_option_id||'');
    }else if(qType==='matching'){
      const lMap=Object.fromEntries((qConfig.left_items||[]).map(i=>[i.id,i.text]));
      const rMap=Object.fromEntries((qConfig.right_items||[]).map(i=>[i.id,i.text]));
      answer.value=(currentStructured.pairs||[]).map(p=>(lMap[p.left_id]||p.left_id)+' ➔ '+(rMap[p.right_id]||p.right_id)).join('\n');
    }else if(qType==='ordering'){
      const itMap=Object.fromEntries((qConfig.items||[]).map(i=>[i.id,i.text]));
      answer.value=(currentStructured.ordered_ids||[]).map(iid=>itMap[iid]||iid).join(' ➔ ');
    }else if(qType==='short_answer'){
      answer.value=currentStructured.text||'';
    }else if(qType==='fill_in_blank'){
      const parts=[];const bDict=currentStructured.blanks||{};
      (qConfig.blanks||[]).forEach((b,idx)=>{parts.push(`(${idx+1}번: ${bDict[b.id]||''})`);});
      answer.value=parts.join(', ');
    }
    if(typeof Event!=='undefined'&&typeof answer.dispatchEvent==='function'){try{answer.dispatchEvent(new Event('input'));}catch(e){answer.oninput?.();}}else{answer.oninput?.();}
  }
  function renderStudentWidget(){
    if(!widgetPane)return;
    widgetPane.replaceChildren();
    if(qType==='true_false'){
      const container=el('div',null,{className:'tf-buttons'});
      const btnTrue=button('⭕ 참 (True)',()=>{
        if(answer.disabled)return;
        currentStructured.selected=true;renderStudentWidget();syncFromWidget();
      },currentStructured.selected!==true);
      btnTrue.className='tf-btn'+(currentStructured.selected===true?' selected':'');
      btnTrue.setAttribute('aria-pressed',String(currentStructured.selected===true));

      const btnFalse=button('❌ 거짓 (False)',()=>{
        if(answer.disabled)return;
        currentStructured.selected=false;renderStudentWidget();syncFromWidget();
      },currentStructured.selected!==false);
      btnFalse.className='tf-btn'+(currentStructured.selected===false?' selected':'');
      btnFalse.setAttribute('aria-pressed',String(currentStructured.selected===false));

      if(answer.disabled){btnTrue.disabled=true;btnFalse.disabled=true;}
      container.append(btnTrue,btnFalse);
      widgetPane.append(container);
    }else if(qType==='multiple_choice'){
      const container=el('div',null,{className:'mc-options',role:'radiogroup',ariaLabel:'보기 선택'});
      (qConfig.options||[]).forEach((opt,idx)=>{
        const isSelected=currentStructured.selected_option_id===opt.id;
        const optBtn=el('button',null,{
          type:'button',
          className:'mc-option-btn'+(isSelected?' selected':''),
          role:'radio',
          ariaChecked:String(isSelected)
        });
        if(answer.disabled)optBtn.disabled=true;
        const numBadge=el('strong',` ${idx+1}. `);
        const label=el('span',opt.text);
        optBtn.append(numBadge,label);
        optBtn.onclick=()=>{
          if(answer.disabled)return;
          currentStructured.selected_option_id=opt.id;
          renderStudentWidget();
          syncFromWidget();
        };
        container.append(optBtn);
      });
      widgetPane.append(container);
    }else if(qType==='matching'){
      const container=el('div',null,{className:'matching-container'});
      container.append(el('p','각 왼쪽 항목에 알맞은 오른쪽 항목을 골라 연결해 보세요.',{className:'muted'}));
      const pairMap={};
      (currentStructured.pairs||[]).forEach(p=>{pairMap[p.left_id]=p.right_id;});
      const rightItems=qConfig.right_items||[];

      (qConfig.left_items||[]).forEach(lItem=>{
        const row=el('div',null,{className:'matching-row'});
        const lLabel=el('div',lItem.text,{className:'matching-left-label'});
        const arrow=el('span','➔',{style:'color: var(--muted); font-size: 1.2rem;'});
        const select=el('select',null,{className:'matching-right-select',ariaLabel:lItem.text+'에 연결할 항목'});
        if(answer.disabled)select.disabled=true;

        const defaultOpt=el('option','-- 선택하세요 --',{value:''});
        select.append(defaultOpt);
        rightItems.forEach(rItem=>{
          const o=el('option',rItem.text,{value:rItem.id});
          if(pairMap[lItem.id]===rItem.id)o.selected=true;
          select.append(o);
        });

        select.onchange=()=>{
          if(answer.disabled)return;
          if(select.value)pairMap[lItem.id]=select.value;
          else delete pairMap[lItem.id];
          currentStructured.pairs=Object.entries(pairMap).map(([left_id,right_id])=>({left_id,right_id}));
          syncFromWidget();
        };

        row.append(lLabel,arrow,select);
        container.append(row);
      });
      widgetPane.append(container);
    }else if(qType==='ordering'){
      const container=el('div',null,{className:'ordering-container'});
      container.append(el('p','위·아래 이동 버튼을 눌러 올바른 순서대로 나열해 보세요.',{className:'muted'}));
      const itemMap=Object.fromEntries((qConfig.items||[]).map(it=>[it.id,it]));
      let ordered=(currentStructured.ordered_ids||[]).filter(id=>itemMap[id]);
      if(ordered.length===0){
        ordered=(qConfig.items||[]).map(it=>it.id);
        currentStructured.ordered_ids=ordered;
      }

      ordered.forEach((iid,idx)=>{
        const it=itemMap[iid];
        if(!it)return;
        const row=el('div',null,{className:'ordering-item'});
        const numBadge=el('strong',`[${idx+1}] `,{style:'color: var(--green); min-width: 32px;'});
        const text=el('span',it.text,{className:'ordering-item-text'});
        const actions=el('div',null,{className:'ordering-item-actions'});

        const upBtn=button('▲ 위로',()=>{
          if(answer.disabled||idx===0)return;
          const temp=ordered[idx];
          ordered[idx]=ordered[idx-1];
          ordered[idx-1]=temp;
          currentStructured.ordered_ids=[...ordered];
          renderStudentWidget();
          syncFromWidget();
        },true);
        upBtn.disabled=answer.disabled||idx===0;

        const downBtn=button('▼ 아래로',()=>{
          if(answer.disabled||idx===ordered.length-1)return;
          const temp=ordered[idx];
          ordered[idx]=ordered[idx+1];
          ordered[idx+1]=temp;
          currentStructured.ordered_ids=[...ordered];
          renderStudentWidget();
          syncFromWidget();
        },true);
        downBtn.disabled=answer.disabled||idx===ordered.length-1;

        actions.append(upBtn,downBtn);
        row.append(numBadge,text,actions);
        container.append(row);
      });
      widgetPane.append(container);
    }else if(qType==='short_answer'){
      const container=el('div',null,{style:'margin: 14px 0;'});
      container.append(el('label','단답형 답안 입력:',{style:'display: block; font-weight: bold; margin-bottom: 8px;'}));
      const input=el('input',null,{
        type:'text',
        className:'short-answer-input',
        placeholder:'정답을 입력하세요',
        value:currentStructured.text||'',
        ariaLabel:'단답형 답안'
      });
      if(answer.disabled)input.disabled=true;
      input.oninput=()=>{
        currentStructured.text=input.value;
        syncFromWidget();
      };
      container.append(input);
      widgetPane.append(container);
    }else if(qType==='fill_in_blank'){
      const container=el('div',null,{className:'fill-blank-text'});
      const bodyText=detail.problem.body||'';
      const blankMap=Object.fromEntries((qConfig.blanks||[]).map(b=>[b.id,b]));
      const currentBlanks=currentStructured.blanks||{};
      const regex=/\[\[blank:([^\]]+)\]\]|\([ _\s]{2,}\)|（[ _\s]{2,}）/g;
      let lastIdx=0,match,fallbackIdx=0;

      while((match=regex.exec(bodyText))!==null){
        const textBefore=bodyText.substring(lastIdx,match.index);
        if(textBefore)container.append(document.createTextNode(textBefore));
        const bid=match[1]||((qConfig.blanks||[])[fallbackIdx]?.id||('b'+(fallbackIdx+1)));
        fallbackIdx++;
        const blankInput=el('input',null,{
          type:'text',
          className:'fill-blank-input',
          placeholder:'빈칸 입력',
          value:currentBlanks[bid]||'',
          ariaLabel:(blankMap[bid]?'빈칸 '+bid:'빈칸')
        });
        if(answer.disabled)blankInput.disabled=true;
        blankInput.oninput=()=>{
          currentBlanks[bid]=blankInput.value;
          currentStructured.blanks=currentBlanks;
          syncFromWidget();
        };
        container.append(blankInput);
        lastIdx=regex.lastIndex;
      }
      const textAfter=bodyText.substring(lastIdx);
      if(textAfter)container.append(document.createTextNode(textAfter));
      widgetPane.append(container);
    }
  }
  if(qType!=='essay'){
    widgetPane=el('div',null,{className:'qtype-student-widget',role:'region',ariaLabel:'문항 풀이 영역'});
    box.append(widgetPane);
    renderStudentWidget();
  }
  if(detail.problem.char_limit)answer.maxLength=detail.problem.char_limit;
  const saved=el('p','저장된 답안을 불러왔습니다.',{role:'status',className:'saved'}),count=el('span');
  const statusRow=el('div',null,{className:'student-answer-status'});add(statusRow,count,saved);box.append(statusRow);
  const answerActions=el('div',null,{className:'student-answer-actions'});box.append(answerActions);
  if(qType!=='essay')count.hidden=true;
  let version=detail.answer?.current_version||0,dirty=false,chain=Promise.resolve(),disposed=false,timer,pending=null,comparisonBtn=null;
  const localClient=crypto.randomUUID?crypto.randomUUID():String(Date.now())+'-'+Math.random(),recovery=card(box,'이 기기에 보관한 답안'),conflicts=el('div');box.append(conflicts);
  let localRevision='',localWrites=Promise.resolve();
  async function preserve(){
    if(typeof EssayOffline==='undefined'||!EssayOffline.ready())return;
    const record={body:answer.value,structured_answer:currentStructured,baseVersion:version,pending,media_ids:[...new Set(pendingMedia)],revision:crypto.randomUUID(),updatedAt:Date.now()};localRevision=record.revision;
    localWrites=localWrites.catch(()=>{}).then(()=>EssayOffline.put(id,localClient,record));
    try{await localWrites;}catch(error){saved.textContent='기기 보관 실패: '+error.message;saved.className='error';}
  }
  const locked=['submitted','resubmission_complete'].includes(detail.answer?.submission_status)||((detail.history||[]).length>0&&!detail.assignment.allow_resubmission);
  const closed=!!detail.assignment.due_at&&Date.now()>Date.parse(detail.assignment.due_at)&&!detail.assignment.allow_late;
  const future=!!detail.assignment.starts_at&&Date.now()<Date.parse(detail.assignment.starts_at);
  answer.disabled=locked||closed||future||detail.assignment.status==='ended'||(detail.assignment.status==='closed'&&!detail.assignment.deadline_extended);
  renderStudentWidget();
  async function save(submit=false) {
    clearTimeout(timer);
    if(disposed)return;
    const sameStructured=(left,right)=>{
      const normalize=value=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===0?null:(value??null);
      return JSON.stringify(normalize(left))===JSON.stringify(normalize(right));
    };
    chain=chain.catch(()=>{}).then(async()=>{
      if(disposed)return;
      if(!submit&&!dirty&&!pending&&!mediaDirty)return;
      if(submit&&(!navigator.onLine||(typeof EssayOffline!=='undefined'&&EssayOffline.isOffline()))){
        if(pending&&pending.submit)pending=null;
        await preserve();
        answer.disabled=false;submitBtn.disabled=false;renderStudentWidget();
        saved.textContent='오프라인에서는 제출할 수 없습니다. 연결 후 제출해 주세요.';saved.className='error';
        notice('오프라인에서는 제출할 수 없습니다. 작성한 답안은 기기에 초안으로 보관했습니다. 연결이 돌아오면 초안이 자동 저장되며, 제출은 직접 눌러야 합니다.',true);
        return;
      }
      const body=answer.value;
      saved.textContent='저장 중…';saved.className='saved is-saving';
      try {
        async function transmit() {
          await preserve();
          const result=await api('answer',pending);
          version=result.version;mediaDirty=JSON.stringify([...new Set(pendingMedia)].sort())!==JSON.stringify([...(pending.media_ids||[])].sort());pending=null;return result;
        }
        if(pending){
          const previous=pending,replayed=await transmit();
          const isSameBody=(previous.body===body);
          const isSameStructured=sameStructured(previous.structured_answer,currentStructured);
          if(previous.submit||(isSameBody&&isSameStructured&&!mediaDirty&&previous.submit===submit)){
            dirty=mediaDirty||(answer.value!==previous.body)||!sameStructured(previous.structured_answer,currentStructured);
            await finished(replayed,previous.submit);
            return;
          }
        }
        pending={
          assignment_id:id,
          body,
          structured_answer:currentStructured?JSON.parse(JSON.stringify(currentStructured)):null,
          expected_version:version,
          submit,
          media_ids:[...new Set(pendingMedia)],
          request_id:crypto.randomUUID?crypto.randomUUID():String(Date.now())+'-'+Math.random().toString(36).slice(2)
        };
        const savedStructured=pending.structured_answer;
        const r=await transmit();
        dirty=mediaDirty||(answer.value!==body)||!sameStructured(currentStructured,savedStructured);
        await finished(r,submit);
      } catch(error) {if(error.status&&error.status<500&&error.status!==401)pending=null;dirty=true;await preserve();saved.textContent='저장 실패: '+error.message+' 기기 보관 상태를 확인하고 재시도해 주세요.';saved.className='error';if(error.status===409)conflicts.hidden=false;throw error;}
    });
    return chain;
  }
  async function finished(r,submitted){
    if(submitted){dirty=false;isSubmitted=true;updateStepBar(answer.value);}
    notice();
    saved.textContent=submitted?'제출 완료 · '+stamp(r.saved_at):'저장됨 · '+stamp(r.saved_at);saved.className='saved';
    if(typeof EssayOffline!=='undefined'&&EssayOffline.ready()){
      if(dirty)await preserve();else{await localWrites.catch(()=>{});await EssayOffline.remove(id,localClient,localRevision);}
    }
    if(submitted){dirty=false;answer.disabled=true;retry.disabled=true;submitBtn.disabled=true;renderStudentWidget();if(comparisonBtn&&r.status==='resubmission_complete')comparisonBtn.hidden=false;await refresh();}
  }
  answer.oninput=()=>{dirty=true;updateStepBar(answer.value);count.textContent=answer.value.length+'자';saved.textContent='저장 대기 중';saved.className='saved is-saving';preserve().then(()=>{if(dirty&&typeof EssayOffline!=='undefined'&&EssayOffline.ready()&&saved.className!=='error')saved.textContent='이 기기에 보관됨 · 서버 저장 대기';});clearTimeout(timer);timer=setTimeout(()=>save().catch(()=>{}),5000);};
  count.textContent=answer.value.length+'자';
  const retry=button('지금 저장·재시도',()=>save(),true);
  beforeNavigate=async()=>{voiceCard?.stopVoiceListening?.();if(dirty)await save();};
  const submitBtn=button('제출하기',async()=>{
    if(!answer.value.trim()&&!pendingMedia.length){await appAlert('아직 답이 비어 있어요. 답을 쓰거나 그림·사진을 넣은 뒤 제출해 주세요.');answer.focus?.();return;}
    if(!await appConfirm('이 답안으로 제출할까요? 제출 후에는 선생님이 허용해야 수정할 수 있어요.',{okLabel:'제출하기'}))return;
    clearTimeout(timer);answer.disabled=true;submitBtn.disabled=true;renderStudentWidget();
    try {await save(true);}catch(error){answer.disabled=false;submitBtn.disabled=false;renderStudentWidget();throw error;}
  });
  retry.disabled=submitBtn.disabled=answer.disabled;
  add(answerActions,submitBtn,retry,button('과제 목록',()=>metroClose(async()=>{if(dirty)await save();await refresh();await render();}),true));
  conflicts.hidden=true;conflicts.append(button('서버 최신 답안과 비교',async()=>{
    const latest=await api('detail?assignment_id='+id);conflicts.replaceChildren(el('h3','서버에 저장된 답안'),el('pre',latest.version?.body||''));
    const blocked=['submitted','resubmission_complete'].includes(latest.answer?.submission_status);
    if(blocked){empty(conflicts,'서버에는 제출된 답안이 있습니다. 기기 답안은 남겨 두고 선생님에게 수정 허용을 요청하세요.');return;}
    conflicts.append(button('기기 답안을 최신 버전 다음에 저장',async()=>{if(!await appConfirm('위 서버 답안도 이력에 남습니다. 현재 기기 답안을 새 버전으로 저장할까요?',{okLabel:'저장하기'}))return;version=latest.answer?.current_version||0;pending=null;await preserve();await save();conflicts.hidden=true;},true));
  },true));
  if(typeof EssayOffline!=='undefined'&&EssayOffline.ready()){
    const records=await EssayOffline.list(id);
    if(!records.length)recovery.hidden=true;
    records.forEach(record=>{
      const row=el('div',null,{className:'recovery-item'});
      row.append(el('p','보관 시각 '+stamp(record.updatedAt),{className:'recovery-time'}));
      row.append(el('pre',record.body,{className:'recovery-body'}));
      recovery.append(row);
      const restored=()=>{row.remove();if(!recovery.querySelector('.recovery-item'))recovery.hidden=true;};
      const restore=button('이 답안 이어 쓰기',async()=>{if(!await appConfirm('기기 보관 답안을 화면에 불러올까요? 서버 답안은 아직 바뀌지 않습니다.',{okLabel:'불러오기'}))return;answer.value=record.body;if(record.structured_answer){currentStructured=record.structured_answer;renderStudentWidget();}version=record.baseVersion;pending=record.pending;pendingMedia=[...new Set(record.media_ids||record.pending?.media_ids||pendingMedia)];dirty=true;count.textContent=answer.value.length+'자';await preserve();await EssayOffline.remove(id,record.client,record.revision);restored();saved.textContent='기기 답안 복원 · 서버 확인 전';},true);restore.disabled=answer.disabled;
      add(row,restore,button('이 기기 보관본 지우기',async()=>{if(!await appConfirm('서버 자료는 유지됩니다. 이 기기의 보관본을 지울까요?',{okLabel:'지우기',danger:true}))return;await EssayOffline.remove(id,record.client,record.revision);restored();},true));
    });
  }else recovery.hidden=true;
  const navigation=detail.navigation||[{assignment_id:id,position:0}],index=navigation.findIndex(n=>n.assignment_id===id);box.prepend?box.prepend(el('p','전체 '+navigation.length+'문항 · 현재 '+(index+1)+'번')):box.append(el('p','전체 '+navigation.length+'문항 · 현재 '+(index+1)+'번'));
  if(index>0)box.append(button('이전 문제',()=>studentAnswer(parent,navigation[index-1].assignment_id),true));if(index+1<navigation.length)box.append(button('다음 문제',()=>studentAnswer(parent,navigation[index+1].assignment_id),true));
  if(closed||future)empty(box,closed?'마감된 과제입니다. 선생님께 기한 연장을 요청해 주세요.':'시작 시간 이후에 작성할 수 있습니다.');
  const resultBox=card(parent,'평가 결과');
  if(detail.result){
    add(resultBox,el('p',detail.result.level|| (detail.result.total_score===null?'선생님의 피드백':'총점 '+detail.result.total_score+'점')),el('p',detail.result.feedback));
    detail.problem.rubrics?.forEach(r=>{if(detail.result.scores?.[r.id]!==undefined)resultBox.append(el('p',r.label+': '+detail.result.scores[r.id]+'/'+r.max_score));});
    if(typeof renderVoiceFeedbackDisplay==='function'){
      api('voice-feedback?assignment_id='+id).then(vf=>{if(vf&&vf.has_feedback)renderVoiceFeedbackDisplay(resultBox,vf);}).catch(()=>{});
    }
  }
  else empty(resultBox,'선생님이 공개한 평가 결과가 아직 없습니다.');
  if((detail.history||[]).length){const history=card(parent,'제출 답안 이력');(detail.history||[]).forEach(v=>{const d=el('details');add(d,el('summary','버전 '+v.version+' · '+stamp(v.submitted_at)),el('pre',v.body));if(v.result)d.append(el('p','당시 공개 피드백: '+v.result.feedback));history.append(d);});}
  if((detail.history||[]).length&&typeof compareView==='function'){comparisonBtn=button('최초·수정 답안 나란히 비교',()=>compareView(parent,id),true);comparisonBtn.hidden=(detail.history||[]).length<2;box.append(comparisonBtn);}
  if(typeof renderPeerReviewCard==='function'){
    renderPeerReviewCard(parent,id);
  }
  if(typeof renderSelfReflection==='function'&&['submitted','resubmission_complete'].includes(detail.answer?.submission_status)){
    renderSelfReflection(parent,id,detail.reflection);
  }
  if(window.StudentHelpRequestWidget){
    const helpHost=el('div');
    parent.append(helpHost);
    window.StudentHelpRequestWidget.create({
      host:helpHost,
      contextType:'assignment',
      contextId:id,
      classId:detail.assignment?.class_id||'',
      title:'수업 중 도움 요청'
    });
  }
  const interval=setInterval(()=>{if(dirty&&!answer.disabled)save().catch(()=>{});},30000);
  const leave=e=>{if(dirty){e.preventDefault();e.returnValue='';}};
  window.addEventListener('beforeunload',leave);
  const reconnect=()=>{if(dirty&&!answer.disabled)save().catch(()=>{});};window.addEventListener('online',reconnect);
  cleanup=()=>{disposed=true;voiceCard?.stopVoiceListening?.();clearTimeout(timer);clearInterval(interval);window.removeEventListener('beforeunload',leave);window.removeEventListener('online',reconnect);if(activeAnswerEditor===editorToken)activeAnswerEditor=null;};
}
// 로그인 뒤 돌아갈 곳: 같은 사이트의 마켓플레이스 또는 승인된 앱 로그인(/api/oidc/authorize?…)만 허용한다.
function safeLoginNext(value){
  if(typeof value!=='string'||value.startsWith('//')||value.includes(String.fromCharCode(92)))return null;
  return /^\/marketplace\.html([?#].*)?$/.test(value)||/^\/api\/oidc\/authorize\?[^#]*$/.test(value)?value:null;
}
async function acceptLogin(authenticated,begun){
  if(resumeSession&&user&&user.id!==authenticated.id){await api('logout',{});throw new Error('작성 중인 답안을 보존하려면 같은 계정으로 로그인해 주세요.');}
  user=authenticated;notice();
  if(role==='teacher'&&authenticated.role==='teacher'){const nextParam=new URLSearchParams(location.search).get('next');const safeNext=safeLoginNext(nextParam);if(safeNext){location.assign(safeNext);return;}}
  if(resumeSession){resumeSession=false;renderPrimaryNav();finishLoginView({animate:true,focus:true});notice('다시 로그인했습니다. 저장 재시도 버튼을 눌러 주세요.');}
  else await start({animateLogin:true,loginStartedAt:begun,recordLogin:role==='teacher',focusAfter:true});
}
// 교사 로그인: 로그인 카드가 그 자리에서 "로그인 중" 화면으로 바뀌고(login-leaf.js), 성공하면 3D 들판 전환(teacher-meadow.js).
function startTeacherLoginLeaf(form){
  if(role!=='teacher'||typeof LoginLeaf==='undefined'||!form?.closest)return null;
  const host=form.closest('.login-panel-inner');
  if(!host)return null;
  if(typeof TeacherMeadow!=='undefined')TeacherMeadow.preload();
  // 3D 연출을 할 때만(오늘 첫 로그인, 움직임 줄이기·고대비 아님, WebGL 가능) 잎이 나가며 1.5배까지 커져
  // 3D 클로즈업 잎과 크기를 맞춘다. 아니면 1(지금과 같다).
  const exitScale=typeof TeacherMeadow!=='undefined'&&TeacherMeadow.introDue?.()===true?1.5:1;
  return LoginLeaf.start({
    host,
    exitScale,
    onRetry:()=>{const field=form.querySelector('input[name="password"]');field?.select?.();field?.focus?.();},
    onForgot:()=>{const details=$('recovery-form')?.closest?.('details');if(details){details.open=true;details.querySelector('summary')?.focus?.();}},
    onResubmit:()=>form.requestSubmit?.(),
  });
}
// 같은 날 두 번째 로그인부터는 연출 없이 대시보드 자료가 준비되는 대로 화면을 넘기고, 들판은 대시보드 뒤에서 서서히 나타난다(teacher-meadow.js introDue).
function teacherIntroSkipped(){return typeof TeacherMeadow==='undefined'||TeacherMeadow.introDue?.()===false;}
async function playTeacherLoginSuccess(leaf,state){
  // 2D 잎이 거의 다 나간 때 3D 장면을 먼저 띄운다: 3D 잎이 들어오는 데 0.45초쯤 걸려,
  // 2D 잎이 나간 직후 바로 들어온다(잎 없는 시간 0.1초 안팎).
  let early=null;
  await leaf.success({onExitNear:()=>{if(!state?.cancelled&&typeof TeacherMeadow!=='undefined')early=TeacherMeadow.play();}});
  // 카드가 커지는 사이 로그인 뒤 단계에서 오류가 나 취소됐으면 3D 장면을 띄우지 않는다
  if(state?.cancelled)return {reveal:Promise.resolve(),leaf};
  const intro=early||(typeof TeacherMeadow!=='undefined'?TeacherMeadow.play():{reveal:Promise.resolve()});
  return {...intro,leaf};
}
// 로그인 성공 뒤 연출 전체(2D 잎 → 3D 들판)의 상한. 화면을 아주 느리게 그리는 기기(그래픽 가속 없는 PC 등)에서도
// 이 시간 안에 대시보드를 보여 준다. 남은 연출은 걷어내고, 들판은 대시보드 뒤에서 서서히 나타난다(빠른 입장과 같은 길).
// 보통 기기의 전체 연출은 약 8초라 그대로 보인다. 3D 전환만의 상한은 teacher-meadow.js LOGIN_REVEAL_DEADLINE_MS.
const TEACHER_LOGIN_INTRO_LIMIT_MS=10000;
function limitTeacherIntro(intro,state,leaf,limitMs=TEACHER_LOGIN_INTRO_LIMIT_MS){
  let timer=null;
  const late=new Promise(resolve=>{timer=setTimeout(()=>{
    state.cancelled=true;
    if(typeof TeacherMeadow!=='undefined')TeacherMeadow.cancel?.();
    resolve();
  },limitMs);});
  const onTime=intro.then(i=>i.reveal).then(()=>clearTimeout(timer));
  return {reveal:Promise.race([onTime,late]),toBackground:()=>Promise.race([intro.then(i=>i.toBackground?.()),late]),leaf};
}
// 학생 로그인: 정사각형이 결과 창(초록 ✓ / 빨강 ✕)으로 바뀌고, 성공하면 시작 타일이 모여든다(student-launch.js).
function studentLaunchFor(){return role==='student'&&typeof StudentLaunch!=='undefined'&&StudentLaunch.active?.()?StudentLaunch:null;}
$('login-form').onsubmit=async e=>{e.preventDefault();if(classSignin?.active()){await classSignin.submit();return;}const begun=typeof performance!=='undefined'?performance.now():null;let leaf=null,succeeded=false;const launch=studentLaunchFor();const introState={cancelled:false};try{const credentials=Object.fromEntries(new FormData(e.target));leaf=startTeacherLoginLeaf(e.target);const authenticated=await api('login',credentials);succeeded=true;if(!resumeSession&&authenticated?.role==='teacher'){try{sessionStorage.setItem('thinkgrow-login-at',String(Date.now()));}catch(_){}}if(role==='student'&&authenticated?.role==='student'&&studentLoginRemember?.())rememberLogin(String(credentials.login||'').trim());if(leaf&&!resumeSession&&authenticated?.role==='teacher'){if(teacherIntroSkipped()){loginIntro={reveal:Promise.resolve(),leaf};}else{if(typeof TeacherMeadow!=='undefined')TeacherMeadow.prepare?.();const intro=playTeacherLoginSuccess(leaf,introState);loginIntro=limitTeacherIntro(intro,introState,leaf);}}else{leaf?.close();leaf=null;}if(launch&&!resumeSession&&authenticated?.role==='student')loginIntro={reveal:launch.success(authenticated.name),student:true};e.target.reset();await acceptLogin(authenticated,begun);}catch(error){if(leaf&&!succeeded){await leaf.fail(error);return;}if(launch&&!succeeded&&await launch.fail(error))return;launch?.reset();introState.cancelled=true;if(leaf&&typeof TeacherMeadow!=='undefined')TeacherMeadow.cancel();loginIntro=null;leaf?.close();showError(error);}};
if($('register-form'))$('register-form').onsubmit=async e=>{e.preventDefault();try{const credentials=Object.fromEntries(new FormData(e.target));const r=await api('register',credentials);e.target.reset();$('created-account').hidden=false;$('created-recovery').textContent='복구 코드: '+r.recovery_code;user=await api('login',{login:credentials.login,password:credentials.password});currentView='setup';await start({animateLogin:true,focusAfter:true});notice('계정을 만들었습니다. 복구 코드를 보관한 뒤 개인 운영 설정을 진행해 주세요.');}catch(error){showError(error);}};
if($('dismiss-recovery'))$('dismiss-recovery').onclick=()=>{$('created-account').hidden=true;$('created-recovery').textContent='';};
if($('brand-home'))$('brand-home').onclick=async event=>{event.preventDefault();if(!user)return;try{closePrimaryNav();if(role==='student')metroStack=[];await render(role==='teacher'?'dashboard':'student-start');}catch(error){showError(error);}};
if($('recovery-form'))$('recovery-form').onsubmit=async e=>{e.preventDefault();try{const r=await api('recover',Object.fromEntries(new FormData(e.target)));e.target.reset();notice('비밀번호를 복구했습니다. 로그인해 주세요.\n새 복구 코드: '+r.recovery_code);}catch(error){showError(error);}};
$('logout').onclick=async()=>{try{if(offlineSession){if(!await appConfirm('이 기기에 보관한 오프라인 수업과 답안을 모두 지울까요? 서버 자료는 유지됩니다.',{okLabel:'지우고 로그아웃',danger:true}))return;await EssayOffline.forgetDevice();EssayOffline.lock();offlineSession=false;writeTeacherStayView(null);location.reload();return;}if(!await appConfirm('현재 입력을 저장하고 로그아웃할까요?',{okLabel:'로그아웃',danger:true}))return;await beforeNavigate();await api('logout',{});try{sessionStorage.removeItem('thinkgrow-login-at');}catch(_){}if(typeof EssayOffline!=='undefined'){if(role==='student'&&EssayOffline.ready()&&await appConfirm('공동 기기를 위해 이 기기에 보관한 답안과 오프라인 과제 보관본을 모두 지울까요? 서버 자료는 유지됩니다.',{okLabel:'지우기',danger:true}))await EssayOffline.clear();EssayOffline.lock();}cleanup();writeTeacherStayView(null);location.reload();}catch(error){showError(error);}};
// Never allow the browser's default credential form navigation before handlers exist.
for(const id of ['login-form','register-form','recovery-form']){
  const submit=$(id)?.querySelector?.('button:not([type]),button[type="submit"]');
  if(submit)submit.disabled=false;
}
initPictureLogin();
try{initStudentLoginHelpers();}catch{}
api('session').then(async r=>{user=r;if(r?.role==='teacher'&&typeof TeacherMeadow!=='undefined')TeacherMeadow.prepareBackground?.();await start();}).catch(async e=>{
  if(role==='student'&&typeof EssayOffline!=='undefined'&&e.status!==401){
    try{
      const resumed=await EssayOffline.resumeOffline();
      if(resumed){await startOffline(resumed);return;}
    }catch(offlineError){
      if(!offlineError.noticeShown)showError(offlineError);
      showLoginView({animate:true});
      return;
    }
  }
  if(e.status!==401)showError(e);
  showLoginView({animate:true});
});


// One named bundle of the essay.js helpers and shared state that two or more other scripts on this
// page use (plan 5-1). The plain global names stay as they are. Every entry reads the current global,
// so a helper that a later script replaced (teacherNavGroups, cleanup, ...) is seen as replaced.
// Only the names that two or more other scripts assign today can be assigned through the bundle.
(function(){
  const read={
    $:()=>$,SUBJECT_OPTIONS:()=>SUBJECT_OPTIONS,add:()=>add,api:()=>api,assignmentView:()=>assignmentView,assignments:()=>assignments,
    beforeNavigate:()=>beforeNavigate,button:()=>button,card:()=>card,classId:()=>classId,classView:()=>classView,classes:()=>classes,
    cleanup:()=>cleanup,el:()=>el,empty:()=>empty,field:()=>field,foldCard:()=>foldCard,guardianLinkPointer:()=>guardianLinkPointer,
    helpNote:()=>helpNote,isCloudMode:()=>isCloudMode,labelled:()=>labelled,leaveCurrentView:()=>leaveCurrentView,localDate:()=>localDate,
    mountUtilityShell:()=>mountUtilityShell,notice:()=>notice,openClassManage:()=>openClassManage,openUtilityPanel:()=>openUtilityPanel,
    option:()=>option,problems:()=>problems,refresh:()=>refresh,render:()=>render,renderPrimaryNav:()=>renderPrimaryNav,role:()=>role,
    section:()=>section,setClassId:()=>setClassId,showError:()=>showError,stamp:()=>stamp,statusText:()=>statusText,studentHome:()=>studentHome,
    studentNavGroups:()=>studentNavGroups,teacherNavGroups:()=>teacherNavGroups,watchClassChange:()=>watchClassChange
  };
  /* eslint-disable no-func-assign */
  const write={
    assignmentView:value=>{assignmentView=value;},beforeNavigate:value=>{beforeNavigate=value;},classView:value=>{classView=value;},
    cleanup:value=>{cleanup=value;},openUtilityPanel:value=>{openUtilityPanel=value;},studentHome:value=>{studentHome=value;},
    studentNavGroups:value=>{studentNavGroups=value;},teacherNavGroups:value=>{teacherNavGroups=value;}
  };
  /* eslint-enable no-func-assign */
  const bundle={};
  for(const name of Object.keys(read))Object.defineProperty(bundle,name,{enumerable:true,get:read[name],set:write[name]});
  window.ThinkGrowUI=Object.freeze(bundle);
})();
