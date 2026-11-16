'use strict';
// Controlled DOM/VM test for cloud/site/cloud-games.js. No browser, Firebase,
// network, real account, storage, or deployment is used.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const root=path.resolve(__dirname,'..');

class Element {
  constructor(tag){
    this.tagName=tag.toLowerCase();this.children=[];this._text='';this._value='';this.checked=false;
    this.disabled=false;this.hidden=false;this.className='';this.id='';this.type='';this.placeholder='';
    this.style={};this.dataset={};
  }
  set textContent(value){this._text=String(value??'');this.children=[];}
  get textContent(){return this._text+this.children.map(child=>child.textContent).join('');}
  get childElementCount(){return this.children.filter(child=>child.tagName!=='#text').length;}
  set value(value){this._value=String(value??'');}
  get value(){return this._value;}
  set innerHTML(_){throw new Error('Unsafe HTML write');}
  get innerHTML(){throw new Error('Unexpected HTML read');}
  append(...values){
    for(let child of values){
      if(!(child instanceof Element)){const text=new Element('#text');text.textContent=child;child=text;}
      child.parentElement=this;this.children.push(child);
    }
  }
  prepend(...values){const prior=this.children;this.children=[];this.append(...values);this.children.push(...prior);}
  replaceChildren(...values){this.children=[];this._text='';this.append(...values);}
  remove(){if(this.parentElement)this.parentElement.children=this.parentElement.children.filter(child=>child!==this);}
  setAttribute(key,value){this[key]=value;}
  addEventListener(){}
  removeEventListener(){}
  dispatchEvent(event){return this['on'+event.type]?.(event);}
  click(){if(!this.disabled)return this.onclick?.();}
  matches(selector){
    const named=selector.match(/^\[name="([^"]+)"\]$/);if(named)return this.name===named[1];
    const id=selector.match(/^#([A-Za-z0-9_-]+)$/);if(id)return this.id===id[1];
    const dotted=selector.split('.');return this.tagName===dotted[0]&&(!dotted[1]||String(this.className||'').split(' ').includes(dotted[1]));
  }
  querySelectorAll(selector){
    const selectors=selector.split(',').map(value=>value.trim()),found=[];
    const visit=element=>{for(const child of element.children){if(selectors.some(item=>child.matches(item)))found.push(child);visit(child);}};
    visit(this);return found;
  }
  querySelector(selector){return this.querySelectorAll(selector)[0]||null;}
  contains(other){return this===other||this.children.some(child=>child.contains(other));}
  scrollIntoView(){}
}

function tick(){return new Promise(resolve=>setImmediate(resolve));}
async function settle(){for(let index=0;index<16;index++)await tick();}

function harness(options={}){
  const ids=new Map(),calls=[],confirms=[];
  for(const id of ['notice','console-feedback','login-required','dashboard','game-usage','game-report','game-report-refresh','controls','games','active-games','active-room-count','panel-operation','game-status-refresh','game-source-filter','game-grade-filter','game-subject-filter','game-mode-filter','builtin-catalog','builtin-section','catalog-section','shared-section','game-room-detail','catalog','installed','share-publish','shared-games','share-detail','my-shares','share-search','submission-form','my-submissions','submission-detail','submission-review-section','review-submissions','share-report-review-section','share-report-review']){
    ids.set(id,new Element('div'));
  }
  ids.get('game-source-filter').value='all';
  const body=new Element('body');
  const state={
    session:{role:'teacher',id:'t2',name:'합성 수신 교사'},
    classes:[{id:'c1',name:'합성 학급'}],
    status:{games:[
      {id:'install-catalog-1',source_module_id:'catalog-game',title:'카탈로그 게임',is_builtin:false,module_status:'installed',version:'1.0.0',runtime_type:'static',studentPath:'/api/games/install-catalog-1/content/index.html',shared:false},
      {id:'shared-source',source_module_id:'shared-source',title:'공유 원본 게임',is_builtin:false,module_status:'installed',version:'1.0.0',runtime_type:'static',studentPath:'/api/games/shared-source/content/index.html',shared:false},
      {id:'share-local-1',source_module_id:'shared-source',title:'이미 받은 게임',is_builtin:false,module_status:'installed',version:'0.9.0',runtime_type:'static',shared:true,shared_share_id:'share-existing',studentPath:'/api/games/share-local-1/content/index.html'},
    ]},
    catalog:[{id:'catalog-game',name:'카탈로그 게임',version:'1.0.0',author:'내장',category:'합성',description:'승인 카탈로그',runtime_type:'static',can_install:true,requires_operator_approval:false}],
    shares:[{
      id:'share-live',title:'공유 받을 게임',description:'설명 <img src=x onerror=bad()>',category:'과학',version:'1.0.0',
      published_at:'2026-10-20T01:02:03+00:00',is_owner:false,package_hash:'a'.repeat(64),package_bytes:2048,
      unpacked_bytes:4096,file_count:3,entry_file:'index.html',signature_status:'not_present',
    },{
      id:'share-existing',title:'이미 받은 게임',description:'기존 사본',category:'수학',version:'0.9.0',
      published_at:'2026-10-19T01:02:03+00:00',is_owner:false,package_hash:'b'.repeat(64),package_bytes:1024,
      unpacked_bytes:2048,file_count:2,entry_file:'index.html',signature_status:'verified',
    }],
    mine:[{
      id:'share-live',title:'공유 받을 게임',description:'설명',category:'과학',version:'1.0.0',
      published_at:'2026-10-20T01:02:03+00:00',is_owner:true,package_hash:'a'.repeat(64),package_bytes:2048,
      unpacked_bytes:4096,file_count:3,entry_file:'index.html',signature_status:'not_present',status:'published',
    }],
    reviewer:true,
    submissions:[{
      id:'sub-approved',title:'내 승인 게임',version:'1.0.0',category:'과학',description:'승인된 제출',
      status:'approved',created_at:'2026-10-20T01:02:03+00:00',updated_at:'2026-10-20T01:10:00+00:00',
      reviewed_at:'2026-10-20T01:10:00+00:00',is_owner:true,installable:true,
      reviewer_view:false,can_review:false,package_hash:'c'.repeat(64),content_hash:'d'.repeat(64),
      package_bytes:2048,unpacked_bytes:4096,file_count:3,entry_file:'index.html',signature_status:'not_present',
    }],
    reviewSubmissions:[{
      id:'sub-pending',title:'검토 대기 게임',version:'1.0.0',category:'사회',description:'검토 대기 제출',
      status:'pending_review',created_at:'2026-10-20T01:20:00+00:00',is_owner:false,
      reviewer_view:true,can_review:true,installable:false,package_hash:'e'.repeat(64),
      content_hash:'f'.repeat(64),package_bytes:2048,unpacked_bytes:4096,file_count:3,
      entry_file:'index.html',signature_status:'not_present',
    }],
    shareReports:[{
      id:'report-open',share_id:'share-live',share_title:'공유 받을 게임',reason:'합성 신고 사유',
      status:'open',created_at:'2026-10-20T01:30:00+00:00',review_note:null,
    }],
    usage:{storage_bytes:2048,storage_limit_bytes:262144000,storage_estimated_for_legacy_installs:false,
      daily_download_bytes:4096,daily_download_limit_bytes:1073741824,date_utc:'2026-10-20'},
    report:{
      class_id:'c1',generated_at:'2026-10-25T05:00:00+00:00',
      scope_note:'게임별 기록 출처가 다릅니다. 게임 간 점수 합산·순위·등급은 만들지 않으며 게임 성찰 과제는 게임 기록에 연결하지 않았습니다.',
      games:[
        {game_id:'question-quiz',title:'문항 퀴즈',subject:'수학',record_kind:'verified_results',
          participation:{source:'gameRooms',room_status:'stopped',joined_count:1,
            students:[{student_id:'s1',name:'김하늘',joined_at:'2026-10-25T02:00:00+00:00',last_seen_at:'2026-10-25T02:20:00+00:00'}]},
          content_results:{verified:true,source:'gameContentProgress',session_count:1,latest_session_id:'sess1',
            latest_result_at:'2026-10-25T02:12:00+00:00',student_count:1,
            students:[{student_id:'s1',name:'김하늘',problems_attempted:2,problems_solved:1,score_total:3,max_score_total:5,
              attempt_count:3,first_attempt_at:'2026-10-25T02:05:00+00:00',first_attempt_correct:false,
              latest_attempt_at:'2026-10-25T02:12:00+00:00',latest_attempt_correct:false,latest_result_at:'2026-10-25T02:12:00+00:00'}]},
          server_checked_answers:null,activity:null,sources:['content_results','participation'],
          notes:['서버가 채점한 문항 게임 결과입니다. 공식 성적이나 학급 경제 점수와 연결되지 않습니다.']},
        {game_id:'fraction_blitz',title:'분수 블리츠',subject:'수학',record_kind:'server_checked_answers',
          participation:{source:'gameRooms',room_status:'running',joined_count:1,
            students:[{student_id:'s1',name:'김하늘',joined_at:'2026-10-25T01:00:00+00:00',last_seen_at:'2026-10-25T01:05:00+00:00'}]},
          content_results:null,
          server_checked_answers:{server_checked:true,source:'gameActivityLogs:mini-answer-v1',answer_count:2,correct_count:1,
            latest_answer_at:'2026-10-25T01:07:00+00:00',student_count:1,
            students:[{student_id:'s1',name:'김하늘',answer_count:2,correct_count:1,latest_answer_at:'2026-10-25T01:07:00+00:00'}]},
          activity:{verified:false,source:'gameActivityLogs',event_count:3,student_count:2,
            latest_event_at:'2026-10-25T01:05:00+00:00',latest_event_type:'minigame_finish',
            students:[{student_id:'s1',name:'김하늘',event_count:2,latest_event_at:'2026-10-25T01:05:00+00:00',latest_event_type:'minigame_finish'}]},
          sources:['server_checked_answers','activity_log','participation'],
          notes:['학생이 기기에서 직접 보고한 활동 기록입니다. 서버가 정답이나 학습 성과를 검증하지 않았습니다.']},
      ],
    },
    reportError:false,
    submissionDetails:{
      'sub-approved':{
        id:'sub-approved',title:'내 승인 게임',version:'1.0.0',category:'과학',description:'승인된 제출',
        status:'approved',created_at:'2026-10-20T01:02:03+00:00',reviewed_at:'2026-10-20T01:10:00+00:00',
        is_owner:true,reviewer_view:false,installable:true,can_review:false,
        package_hash:'c'.repeat(64),content_hash:'d'.repeat(64),package_bytes:2048,
        unpacked_bytes:4096,file_count:3,entry_file:'index.html',signature_status:'not_present',
        source_type:'teacher_submission',
        package:{manifest:{name:'내 승인 게임',version:'1.0.0'},files:[{path:'index.html',bytes:512}],
          files_truncated:false,entry_preview:'<h1>내 승인 게임</h1>',entry_preview_truncated:false,
          verification:{zip_inspection:'passed',manifest_identity:'matched',entry_file:'present',sha256:'pinned',
            source:'approved_submission',signature:'not_present'},terms_version:'teacher-game-submission-v1'},
      },
      'sub-pending':{
        id:'sub-pending',title:'검토 대기 게임',version:'1.0.0',category:'사회',description:'검토 대기 제출',
        status:'pending_review',created_at:'2026-10-20T01:20:00+00:00',is_owner:false,
        reviewer_view:true,can_review:true,installable:false,package_hash:'e'.repeat(64),
        content_hash:'f'.repeat(64),package_bytes:2048,unpacked_bytes:4096,file_count:3,
        entry_file:'index.html',signature_status:'not_present',source_type:'teacher_submission',
        package:{manifest:{name:'검토 대기 게임',version:'1.0.0'},files:[{path:'index.html',bytes:512}],
          files_truncated:false,entry_preview:'<h1>검토 대기 게임</h1>',entry_preview_truncated:false,
          verification:{zip_inspection:'passed',manifest_identity:'matched',entry_file:'present',sha256:'pinned',
            source:'teacher_submission',signature:'not_present'},terms_version:'teacher-game-submission-v1'},
      },
    },
    inspect:{
      title:'검사한 제출 게임',version:'1.0.0',category:'과학',description:'검사 미리보기',
      package_hash:'1'.repeat(64),content_hash:'2'.repeat(64),package_bytes:1024,unpacked_bytes:2048,
      file_count:3,entry_file:'index.html',signature_status:'not_present',source_type:'teacher_submission',
      verification:{zip_inspection:'passed',manifest_identity:'matched',entry_file:'present',sha256:'pinned',
        source:'teacher_submission',signature:'not_present'},
      files:[{path:'index.html',bytes:512},{path:'assets/game.js',bytes:512}],
      files_truncated:false,entry_preview:'<h1>검사한 제출 게임</h1>',entry_preview_truncated:false,
    },
    detail:{
      id:'share-live',title:'공유 받을 게임',description:'설명 <img src=x onerror=bad()>',category:'과학',version:'1.0.0',
      published_at:'2026-10-20T01:02:03+00:00',is_owner:false,package_hash:'a'.repeat(64),package_bytes:2048,
      unpacked_bytes:4096,file_count:3,entry_file:'index.html',signature_status:'not_present',
      package:{
        manifest:{name:'공유 받을 게임',version:'1.0.0',category:'과학',description:'설명',runtime_type:'static',persists_data:false},
        files:[{path:'index.html',bytes:512},{path:'assets/game.js',bytes:1024}],files_truncated:false,
        entry_preview:'<h1>공유 받을 게임</h1><script>window.x=1;</script>',entry_preview_truncated:false,
        verification:{zip_inspection:'passed',manifest_identity:'matched',entry_file:'present',sha256:'pinned',signature:'not_present',signature_key_id:null},
        terms_version:'teacher-classroom-game-reuse-v1',
      },
    },
  };
  state.reviewer=options.reviewer!==false;
  if(options.classes)state.classes=options.classes;
  state.statusByClass=options.statusByClass||null;
  state.reportByClass=options.reportByClass||null;
  state.deferStatus=options.deferStatus||[];
  state.deferReport=options.deferReport||[];
  state.pendingStatus={};
  state.pendingReport={};
  const document={
    body,
    createElement:tag=>new Element(tag),
    getElementById:id=>ids.get(id)||null,
  };
  const fetch=async(url,options={})=>{
    const parsed=new URL(url,'https://school.test');
    const action=parsed.pathname;
    const data=options.body?JSON.parse(options.body):undefined;
    calls.push({action,data,search:parsed.search});
    if(action==='/api/essay/session')return {ok:true,status:200,json:async()=>state.session};
    if(action==='/api/essay/classes')return {ok:true,status:200,json:async()=>state.classes};
    if(action==='/api/games/usage')return {ok:true,status:200,json:async()=>state.usage};
    if(action==='/api/games/report'){
      const cid=parsed.searchParams.get('class_id')||'';
      const payload=()=>state.reportError
        ?{ok:false,status:500,json:async()=>({error:'합성 리포트 조회 실패'})}
        :{ok:true,status:200,json:async()=>(state.reportByClass?.[cid]||state.report)};
      if(state.deferReport.includes(cid))return new Promise(resolve=>{state.pendingReport[cid]=()=>resolve(payload());});
      return payload();
    }
    if(action==='/api/games/catalog')return {ok:true,status:200,json:async()=>({catalog:state.catalog})};
    if(action==='/api/games/status'){
      const cid=parsed.searchParams.get('class_id')||'';
      const payload=()=>({ok:true,status:200,json:async()=>(state.statusByClass?.[cid]||state.status)});
      if(state.deferStatus.includes(cid))return new Promise(resolve=>{state.pendingStatus[cid]=()=>resolve(payload());});
      return payload();
    }
    if(action==='/api/games/submissions'&&options.method!=='POST')return {ok:true,status:200,json:async()=>({submissions:state.submissions,reviewer:state.reviewer})};
    if(action==='/api/games/submissions/review')return {ok:true,status:200,json:async()=>({submissions:state.reviewSubmissions,reviewer:true})};
    if(action==='/api/games/reports'&&options.method!=='POST')return {ok:true,status:200,json:async()=>({reports:state.shareReports,reviewer:true})};
    if(action==='/api/games/submissions/inspect'){
      if(!data?.package_base64)return {ok:false,status:400,json:async()=>({error:'missing package'})};
      return {ok:true,status:200,json:async()=>state.inspect};
    }
    if(action==='/api/games/submissions'&&options.method==='POST'){
      if(data?.privacy_confirmed!==true)return {ok:false,status:400,json:async()=>({error:'privacy confirmation required'})};
      const created={id:'sub-new',title:state.inspect.title,version:state.inspect.version,category:state.inspect.category,
        status:'pending_review',created_at:'2026-10-20T02:00:00+00:00',is_owner:true,reviewer_view:false,
        installable:false,can_review:false,package_hash:state.inspect.package_hash,content_hash:state.inspect.content_hash,
        package_bytes:state.inspect.package_bytes,unpacked_bytes:state.inspect.unpacked_bytes,
        file_count:state.inspect.file_count,entry_file:state.inspect.entry_file,signature_status:'not_present',source_type:'teacher_submission'};
      state.submissions=[...state.submissions,created];
      state.submissionDetails['sub-new']={...created,package:{manifest:state.inspect.manifest||{name:created.title,version:created.version},
        files:state.inspect.files,files_truncated:false,entry_preview:state.inspect.entry_preview,
        entry_preview_truncated:false,verification:state.inspect.verification,terms_version:'teacher-game-submission-v1'}};
      return {ok:true,status:200,json:async()=>created};
    }
    if(action.startsWith('/api/games/submissions/sub-')&&options.method!=='POST'){
      const id=action.split('/').pop();
      if(!state.submissionDetails[id])return {ok:false,status:404,json:async()=>({error:'submission not found'})};
      return {ok:true,status:200,json:async()=>state.submissionDetails[id]};
    }
    if(action==='/api/games/submissions/sub-approved/install'){
      state.status={games:[...state.status.games,{id:'install-sub-approved',source_module_id:'approved-source',
        title:'내 승인 게임',is_builtin:false,module_status:'installed',version:'1.0.0',runtime_type:'static',
        source_type:'approved_submission',studentPath:'/api/games/install-sub-approved/content/index.html',shared:false}]};
      return {ok:true,status:200,json:async()=>({success:true,module_id:'install-sub-approved',
        source_module_id:'approved-source',version:'1.0.0',source_type:'approved_submission',
        status:'installed',already_installed:false,submission_id:'sub-approved'})};
    }
    if(action==='/api/games/submissions/sub-pending/approve'){
      state.reviewSubmissions=state.reviewSubmissions.filter(item=>item.id!=='sub-pending');
      state.submissionDetails['sub-pending']={...state.submissionDetails['sub-pending'],status:'approved',
        reviewed_at:'2026-10-20T02:05:00+00:00',can_review:false};
      return {ok:true,status:200,json:async()=>state.submissionDetails['sub-pending']};
    }
    if(action==='/api/games/ptr-1/versions')return {ok:true,status:200,json:async()=>({module_id:'ptr-1',follow:'pinned',pinned_version:'1.0.0',versions:state.ptrVersions||[]})};
    if(action==='/api/games/ptr-1/version'){state.versionPosts=[...(state.versionPosts||[]),data];return {ok:true,status:200,json:async()=>({success:true})};}
    if(action==='/api/games/install-catalog-1/start')return {ok:true,status:200,json:async()=>({success:true,room_code:'4321',status:'running'})};
    if(action==='/api/games/install-catalog-1/uninstall')return {ok:true,status:200,json:async()=>({success:true,module_id:'install-catalog-1',data_kept:true})};
    if(action==='/api/games/shares')return {ok:true,status:200,json:async()=>({shares:state.shares})};
    if(action==='/api/games/shares/mine')return {ok:true,status:200,json:async()=>({shares:state.mine})};
    if(action==='/api/games/shares/share-live')return {ok:true,status:200,json:async()=>state.detail};
    if(action==='/api/games/shares/share-live/install'){
      state.status={games:[...state.status.games,{id:'share-local-2',title:'공유 받을 게임',is_builtin:false,module_status:'installed',version:'1.0.0',runtime_type:'static',shared:true,shared_share_id:'share-live',studentPath:'/api/games/share-local-2/content/index.html'}]};
      return {ok:true,status:200,json:async()=>({success:true,module_id:'share-local-2',share_id:'share-live',version:'1.0.0',status:'installed',already_installed:false})};
    }
    if(action==='/api/games/shares/share-live/report')return {ok:true,status:200,json:async()=>({id:'report-new',status:'open',already_reported:false})};
    if(action==='/api/games/reports/report-open/review'){
      const decision=data?.decision||'dismissed';
      state.shareReports=state.shareReports.map(item=>item.id==='report-open'?{...item,status:decision,review_note:data?.note||''}:item);
      return {ok:true,status:200,json:async()=>({id:'report-open',status:decision,share_id:'share-live'})};
    }
    if(action==='/api/games/shares/publish')return {ok:true,status:200,json:async()=>({id:'share-published',status:'published',title:'공유 원본 게임',version:'1.0.0'})};
    if(action==='/api/games/shares/withdraw'){
      state.mine=state.mine.map(item=>item.id==='share-live'?{...item,status:'withdrawn',withdrawn_at:'2026-10-20T02:00:00+00:00'}:item);
      state.shares=state.shares.filter(item=>item.id!=='share-live');
      return {ok:true,status:200,json:async()=>({id:'share-live',status:'withdrawn'})};
    }
    return {ok:false,status:501,json:async()=>({error:'UNMOCKED '+action})};
  };
  class OptionElement extends Element{
    constructor(text,value){super('option');this.textContent=text;this.value=value;}
  }
  class MockFileReader{
    readAsDataURL(_file){this.result='data:application/zip;base64,UEsDBA==';setTimeout(()=>this.onload?.(),0);}
  }
  const context=vm.createContext({
    document,URL,URLSearchParams,Date,Map,Set,console,Option:OptionElement,FileReader:MockFileReader,
    location:{origin:'https://school.test',protocol:'https:',hostname:'school.test',pathname:'/cloud-games.html',
      href:'https://school.test/cloud-games.html',search:'',hash:''},
    history:{replaceState(){}},
    window:{GameConsoleUI:{closeRoom(){},openRoom(){},activate(){}}},
    appConfirm:async(text,options)=>{confirms.push({text,options});return true;},
    fetch,setTimeout,clearTimeout,
  });
  context.window=Object.assign(context.window,{addEventListener(){},removeEventListener(){}});
  return {context,ids,calls,state,confirms};
}

function button(root,label){const found=root.querySelectorAll('button').find(item=>item.textContent===label);assert.ok(found,'Missing button '+label);return found;}

(async()=>{
  const consoleSource=fs.readFileSync(path.join(root,'cloud/site/cloud-games.js'),'utf8');
  assert.doesNotMatch(consoleSource,/\b(window\.)?confirm\(/,'game console must use appConfirm, not the browser confirm()');
  const consoleHtml=fs.readFileSync(path.join(root,'cloud/site/cloud-games.html'),'utf8');
  const dialogAt=consoleHtml.indexOf('src="/학생용_프로그램/app-dialog.js"');
  assert.ok(dialogAt>-1&&dialogAt<consoleHtml.indexOf('src="/cloud-games.js"'),'app-dialog.js must load before cloud-games.js');
  const h=harness();
  vm.runInContext(fs.readFileSync(path.join(root,'cloud/site/cloud-games.js'),'utf8'),h.context,{filename:'cloud-games.js'});
  await settle();

  const usage=h.ids.get('game-usage');
  assert.match(usage.textContent,/2\.0 KB/);
  assert.match(usage.textContent,/250\.0 MB/);
  assert.match(usage.textContent,/오늘\(UTC\) 다운로드/);

  // A08: the class game report is rendered with explicit provenance and no
  // cross-game sum/rank/grade.
  const report=h.ids.get('game-report');
  const reportCall=h.calls.find(call=>call.action==='/api/games/report');
  assert.ok(reportCall,'the console must request the class game report');
  assert.equal(reportCall.search,'?class_id=c1','the report request must be scoped to the selected class');
  assert.match(report.textContent,/게임별 기록 출처가 다릅니다/);
  assert.match(report.textContent,/순위/);
  assert.match(report.textContent,/문항 퀴즈/);
  assert.match(report.textContent,/분수 블리츠/);
  // Server-graded question results keep their own trust label and real fields.
  assert.match(report.textContent,/서버 확인 학습 기록/);
  assert.match(report.textContent,/해결 문항/);
  assert.match(report.textContent,/3 \/ 5/);
  assert.match(report.textContent,/최초 시도/);
  assert.match(report.textContent,/오답/);
  assert.match(report.textContent,/서버 확인 답안 연습 기록/);
  assert.match(report.textContent,/서버 정답표와 대조한 답안/);
  assert.match(report.textContent,/직접 풀이 여부는 확인되지 않습니다/);
  assert.match(report.textContent,/정답 1 \/ 제출 2/);
  assert.match(report.textContent,/정답 \/ 제출/);
  // Self-reported minigame activity is labelled as unverified self-report.
  // A game whose primary kind is server-checked answers still shows its
  // self-reported activity under its own unverified label.
  assert.match(report.textContent,/학생 자기 보고 활동/);
  assert.match(report.textContent,/학습 성과를 검증하지 않았습니다/);
  // Participation is a connection record, not a learning result.
  assert.match(report.textContent,/게임 방 참여 기록/);
  assert.match(report.textContent,/학습 결과가 아님/);

  const catalog=h.ids.get('catalog');
  assert.match(catalog.textContent,/카탈로그 게임/);
  assert.match(catalog.textContent,/이미 설치되어 있습니다/);
  const games=h.ids.get('games');
  await button(games,'학급 방 열기 · QR/코드 만들기').click();await settle();
  const startCall=h.calls.find(call=>call.action==='/api/games/install-catalog-1/start');
  assert.ok(startCall,'room actions must use the install id, not the catalog id');
  assert.deepEqual(startCall.data,{class_id:'c1'});
  const installed=h.ids.get('installed');
  await button(installed,'내 설치본 제거').click();await settle();
  const uninstallCall=h.calls.find(call=>call.action==='/api/games/install-catalog-1/uninstall');
  assert.ok(uninstallCall,'uninstall must use the install id');
  assert.deepEqual(uninstallCall.data,{keep_data:true});

  const publish=h.ids.get('share-publish');
  assert.match(publish.textContent,/공유할 권리/);
  assert.match(publish.textContent,/개인정보나 학생자료가 패키지에 포함되어 있지 않습니다/);
  assert.match(publish.textContent,/플랫폼은 권리나 학교 승인을 인증하지/);
  const shareSelect=publish.querySelector('#shareGameSelect');
  assert.ok(shareSelect);assert.ok(shareSelect.children.some(option=>option.value==='shared-source'));
  assert.ok(shareSelect.children.some(option=>option.value==='install-catalog-1'),'publish selection must carry the install id');
  assert.ok(shareSelect.children.some(option=>option.value==='share-local-1'),'recipient-owned shared copies can be re-shared');
  shareSelect.value='install-catalog-1';
  publish.querySelector('#shareGameRightsAck').checked=true;
  publish.querySelector('#shareGamePrivacyAck').checked=true;
  publish.querySelector('#shareGameDescription').value='교사 공유 설명';
  publish.querySelector('#shareGameTags').value='과학, 4학년';
  publish.querySelector('#shareGameSubject').value='과학';
  publish.querySelector('#shareGameGrade').value='4학년';
  await button(publish,'선택한 게임을 자료실에 게시').click();await settle();
  const publishCall=h.calls.find(call=>call.action==='/api/games/shares/publish');
  assert.deepEqual(publishCall.data,{module_id:'install-catalog-1',rights_confirmed:true,privacy_reviewed:true,description:'교사 공유 설명',tags:['과학','4학년'],subject:'과학',grade_band:'4학년'});

  const shared=h.ids.get('shared-games');
  assert.match(shared.textContent,/공유 받을 게임/);
  assert.match(shared.textContent,/이미 내 계정에 복사되어 있습니다/);
  assert.equal(shared.querySelectorAll('img').length,0);
  assert.equal(shared.querySelectorAll('script').length,0);
  await button(shared,'상세 내용과 검증 결과 보기').click();await settle();

  const detail=h.ids.get('share-detail');
  assert.match(detail.textContent,/ZIP 구조: 통과/);
  assert.match(detail.textContent,/패키지 해시\(SHA-256\)/);
  assert.match(detail.textContent,/서명 없는 정적 패키지/);
  assert.match(detail.textContent,/assets\/game\.js/);
  assert.equal(detail.querySelectorAll('img').length,0);
  assert.equal(detail.querySelectorAll('script').length,0);
  const preview=detail.querySelector('pre');
  assert.ok(preview);assert.equal(preview.textContent,'<h1>공유 받을 게임</h1><script>window.x=1;</script>');
  assert.equal(detail.querySelectorAll('script').length,0);

  const ack=detail.querySelector('#shareInstallAck');
  const reportReason=detail.querySelector('textarea');
  assert.ok(reportReason,'a teacher can report a shared game from its review detail');
  reportReason.value='실제 신고가 아닌 UI 합성 검증';
  await button(detail,'이 공유 게임 신고').click();await settle();
  assert.ok(h.calls.some(call=>call.action==='/api/games/shares/share-live/report'
    &&call.data.reason==='실제 신고가 아닌 UI 합성 검증'));
  assert.match(h.ids.get('notice').textContent,/신고를 접수/);
  const installButton=button(detail,'확인한 게임을 내 설치 목록으로 복사');
  assert.equal(installButton.disabled,true);
  ack.checked=true;ack.onchange();assert.equal(installButton.disabled,false);
  await installButton.click();await settle();
  const installCall=h.calls.find(call=>call.action==='/api/games/shares/share-live/install');
  assert.ok(installCall);assert.deepEqual(installCall.data,{reviewed:true});
  assert.match(h.ids.get('notice').textContent,/내 설치 목록으로 복사/);
  assert.match(detail.textContent,/이미 내 계정의 설치 목록에 복사되어 있습니다/);
  assert.ok(detail.querySelector('textarea'),'a teacher can still report a share after installing it');

  const search=h.ids.get('share-search').querySelector('input');
  search.value='이미 받은';search.oninput();await settle();
  assert.match(shared.textContent,/이미 받은 게임/);
  assert.doesNotMatch(shared.textContent,/공유 받을 게임/);
  search.value='없는 검색어';search.oninput();await settle();
  assert.match(shared.textContent,/검색 결과가 없습니다/);

  const mine=h.ids.get('my-shares');
  await button(mine,'이 게임 공유 철회').click();await settle();
  const withdrawCall=h.calls.find(call=>call.action==='/api/games/shares/withdraw');
  assert.ok(withdrawCall);assert.deepEqual(withdrawCall.data,{id:'share-live'});
  assert.match(mine.textContent,/철회됨/);

  assert.equal(h.calls.some(call=>String(call.action).startsWith('/api/games/shares/')&&call.action.includes('publish')&&!call.data?.rights_confirmed),false);

  const reviewSection=h.ids.get('submission-review-section');
  assert.equal(reviewSection.hidden,false,'server-confirmed reviewer sees the review section');
  const submissionForm=h.ids.get('submission-form');
  const fileInput=submissionForm.querySelector('#gameSubmissionFile');
  assert.ok(fileInput);
  fileInput.files=[{size:1024,name:'synthetic-game.zip'}];
  await fileInput.onchange();await settle();
  const inspectCall=h.calls.find(call=>call.action==='/api/games/submissions/inspect');
  assert.ok(inspectCall);assert.equal(inspectCall.data.package_base64,'UEsDBA==');
  assert.match(submissionForm.textContent,/검사한 제출 게임/);
  assert.match(submissionForm.textContent,/검사 결과/);
  assert.match(submissionForm.textContent,/교사 제출\(검토 필요\)/);
  submissionForm.querySelector('#submissionPrivacyAck').checked=true;
  await button(submissionForm,'검토 요청 제출').click();await settle();
  const submitCall=h.calls.find(call=>call.action==='/api/games/submissions'&&call.data?.privacy_confirmed===true);
  assert.ok(submitCall);assert.equal(submitCall.data.package_base64,'UEsDBA==');
  assert.match(h.ids.get('my-submissions').textContent,/검토 대기/);

  const mySubmissions=h.ids.get('my-submissions');
  await button(mySubmissions,'제출 상세와 검증 결과 보기').click();await settle();
  const submissionDetail=h.ids.get('submission-detail');
  assert.match(submissionDetail.textContent,/서버 검토자가 승인한 교사 제출 패키지/);
  assert.match(submissionDetail.textContent,/서명 검증과 검토자 승인은 서로 다른 출처/);
  const submissionAck=submissionDetail.querySelector('#submissionInstallAck');
  const submissionInstall=button(submissionDetail,'승인된 제출을 내 설치 목록으로 복사');
  assert.equal(submissionInstall.disabled,true);
  submissionAck.checked=true;submissionAck.onchange();assert.equal(submissionInstall.disabled,false);
  await submissionInstall.click();await settle();
  const submissionInstallCall=h.calls.find(call=>call.action==='/api/games/submissions/sub-approved/install');
  assert.ok(submissionInstallCall);assert.deepEqual(submissionInstallCall.data,{reviewed:true});
  assert.match(h.ids.get('notice').textContent,/승인된 제출을 내 설치 목록으로 복사/);

  const reviewList=h.ids.get('review-submissions');
  assert.match(reviewList.textContent,/검토 대기 게임/);
  await button(reviewList,'검토 상세 보기').click();await settle();
  assert.match(submissionDetail.textContent,/검토 대기/);
  await button(submissionDetail,'이 제출을 승인').click();await settle();
  // Approval asks through the in-app dialog (never the browser confirm()).
  assert.ok(h.confirms.some(item=>/이 제출 패키지를 승인할까요/.test(item.text)&&item.options?.okLabel==='승인'));
  const approveCall=h.calls.find(call=>call.action==='/api/games/submissions/sub-pending/approve');
  assert.ok(approveCall);
  // A private (not marketplace) teacher submission reads as a private approval.
  assert.match(submissionDetail.textContent,/비공개 승인 완료/);
  assert.match(submissionDetail.textContent,/승인 철회/);

  const reportSection=h.ids.get('share-report-review-section');
  const reportGrid=h.ids.get('share-report-review');
  assert.equal(reportSection.hidden,false,'server-confirmed reviewer sees the share-report queue');
  assert.match(reportGrid.textContent,/합성 신고 사유/);
  await button(reportGrid,'게시 중단으로 처리').click();await settle();
  const reviewReportCall=h.calls.find(call=>call.action==='/api/games/reports/report-open/review');
  assert.ok(reviewReportCall);assert.deepEqual(reviewReportCall.data,{decision:'withdrawn',note:''});
  assert.match(h.ids.get('notice').textContent,/신고 검토와 게시 중단/);

  // A08: loading, fetch error, and legitimate empty must stay distinct. An
  // error is never rendered as a no-records or non-participation result.
  h.state.reportError=true;
  const reportRefresh=h.ids.get('game-report-refresh');
  await reportRefresh.onclick({currentTarget:reportRefresh});await settle();
  assert.match(report.textContent,/게임별 리포트를 불러오지 못했습니다/);
  assert.doesNotMatch(report.textContent,/저장된 게임 기록이 없습니다/);
  assert.doesNotMatch(report.textContent,/결과 자료 없음/);
  h.state.reportError=false;
  h.state.report={class_id:'c1',generated_at:'2026-10-25T06:00:00+00:00',
    scope_note:'게임별 기록 출처가 다릅니다. 게임 간 점수 합산·순위·등급은 만들지 않습니다.',games:[]};
  await reportRefresh.onclick({currentTarget:reportRefresh});await settle();
  assert.match(report.textContent,/저장된 게임 기록이 없습니다/);
  assert.match(report.textContent,/조회 오류가 아닙니다/);

  // A08: switching class must invalidate an in-flight report immediately. A slow
  // response for class A must not render after class B is selected, even before
  // class B's own status/report responses arrive; class B must render normally.
  const race=harness({
    classes:[{id:'cA',name:'A반'},{id:'cB',name:'B반'}],
    statusByClass:{cA:{games:[]},cB:{games:[]}},
    reportByClass:{
      cA:{class_id:'cA',generated_at:'2026-10-25T07:00:00+00:00',scope_note:'A반 리포트 표식',games:[]},
      cB:{class_id:'cB',generated_at:'2026-10-25T07:01:00+00:00',scope_note:'B반 리포트 표식',games:[]},
    },
    deferStatus:['cA','cB'],
    deferReport:['cA','cB'],
  });
  vm.runInContext(fs.readFileSync(path.join(root,'cloud/site/cloud-games.js'),'utf8'),race.context,{filename:'cloud-games.js'});
  await settle();
  assert.ok(race.state.pendingStatus.cA,'startup status for the first class must be in flight');
  race.state.pendingStatus.cA();await settle();
  assert.ok(race.state.pendingReport.cA,'the first class report request must be in flight');
  const raceReport=race.ids.get('game-report');
  const raceSelect=race.ids.get('controls').querySelector('#game-class-select');
  assert.ok(raceSelect,'class selector must exist');
  raceSelect.value='cB';
  const switching=raceSelect.onchange();  // do not await: class B status is deferred
  await settle();
  assert.ok(race.state.pendingStatus.cB,'class B status request must be in flight');
  // Return the slow class-A report while class B is still loading.
  race.state.pendingReport.cA();await settle();
  assert.doesNotMatch(raceReport.textContent,/A반 리포트 표식/,
    'a stale class-A report must never render after switching to class B');
  // Complete class B: its status and then its report must render normally.
  race.state.pendingStatus.cB();await settle();
  assert.ok(race.state.pendingReport.cB,'class B report request must follow its status');
  race.state.pendingReport.cB();await settle();
  await switching;
  assert.match(raceReport.textContent,/B반 리포트 표식/);
  assert.doesNotMatch(raceReport.textContent,/A반 리포트 표식/);
  // Deselecting the class must clear the previous result, not keep it on screen.
  raceSelect.value='';
  const clearing=raceSelect.onchange();await settle();
  await clearing;
  assert.match(raceReport.textContent,/학급을 선택하면/);
  assert.doesNotMatch(raceReport.textContent,/B반 리포트 표식/);

  const general=harness({reviewer:false});
  vm.runInContext(fs.readFileSync(path.join(root,'cloud/site/cloud-games.js'),'utf8'),general.context,{filename:'cloud-games.js'});
  await settle();
  assert.equal(general.ids.get('submission-review-section').hidden,true,'non-reviewers do not get a review console');
  assert.equal(general.ids.get('share-report-review-section').hidden,true,'non-reviewers do not get a share-report console');
  assert.ok(general.ids.get('submission-form').querySelector('#gameSubmissionFile'));
  assert.equal(general.calls.some(call=>call.action==='/api/games/submissions/review'),false);

  // GAME-P2: version picker. Only pointer installs get it; radio names are per game.
  assert.match(consoleSource,/\/versions'/);assert.match(consoleSource,/\/version'/);
  assert.match(consoleSource,/'ver-'\+game\.id/,'radio name must differ per game');
  assert.doesNotMatch(consoleSource,/innerHTML/,'cloud-games.js must not use innerHTML');
  const vp=harness();
  const ptr=(id,extra)=>({id,source_module_id:id,title:'포인터 '+id,is_builtin:false,module_status:'installed',version:'1.0.0',runtime_type:'static',studentPath:'/api/games/'+id+'/content/index.html',shared:true,shared_share_id:'s-'+id,...extra});
  vp.state.status={games:[
    ptr('ptr-1',{follow:'pinned',pinned_version:'1.0.0',latest_version:'1.1.0'}),
    ptr('ptr-2',{follow:'latest',pinned_version:null,latest_version:'1.0.0'}),
    ptr('ptr-3',{follow:'pinned',pinned_version:'1.0.0',latest_version:null,module_status:'revoked'}),
    {id:'old-1',source_module_id:'old-1',title:'옛 복사 게임',is_builtin:false,module_status:'installed',version:'1.0.0',runtime_type:'static',studentPath:'/x',shared:true,shared_share_id:'s-old'},
    {id:'cat-1',source_module_id:'cat-1',title:'카탈로그 설치 게임',is_builtin:false,module_status:'installed',version:'1.0.0',runtime_type:'static',studentPath:'/z',source_type:'approved_catalog',catalog_id:'cat-x'},
    {id:'old-2',source_module_id:'old-2',title:'직접 올린 게임',is_builtin:false,module_status:'installed',version:'1.0.0',runtime_type:'static',studentPath:'/y',legacy_private:true},
  ]};
  vp.state.ptrVersions=[{version:'1.0.0',approved_at:'2026-11-01T00:00:00+00:00',file_count:3},{version:'1.1.0',approved_at:'2026-11-10T00:00:00+00:00',file_count:4}];
  vm.runInContext(consoleSource,vp.context,{filename:'cloud-games.js'});
  await settle();
  const installedGrid=vp.ids.get('installed');
  const cardOf=title=>installedGrid.children.find(card=>card.textContent.includes(title));
  const p1=cardOf('포인터 ptr-1');
  assert.match(p1.textContent,/버전 1\.0\.0에 고정되어 있습니다/);
  assert.match(p1.textContent,/새 버전 1\.1\.0이 있습니다/);
  assert.match(p1.textContent,/공유 받은 게임입니다\. 승인된 공용 파일을 함께 씁니다\./);
  assert.doesNotMatch(p1.textContent,/독립 설치본/);
  assert.match(cardOf('포인터 ptr-2').textContent,/최신 승인 버전을 따라갑니다 · 지금 버전 1\.0\.0/);
  const p3=cardOf('포인터 ptr-3');
  assert.match(p3.textContent,/이 버전은 검토 결과 사용이 중단되었습니다/);
  button(p3,'버전 관리');
  assert.match(cardOf('옛 복사 게임').textContent,/독립 설치본으로 저장되어 있습니다/);
  assert.equal(cardOf('옛 복사 게임').querySelectorAll('button').some(item=>item.textContent==='버전 관리'),false);
  assert.doesNotMatch(cardOf('카탈로그 설치 게임').textContent,/예전 방식/);
  assert.match(cardOf('직접 올린 게임').textContent,/예전 방식 설치본\(내 계정 전용 사본\)/);
  assert.equal(cardOf('직접 올린 게임').querySelectorAll('button').some(item=>item.textContent==='버전 관리'),false);

  const open1=button(p1,'버전 관리');
  await open1.onclick();await settle();
  assert.ok(vp.calls.some(call=>call.action==='/api/games/ptr-1/versions'&&call.data===undefined));
  const radios=p1.querySelectorAll('input');
  assert.equal(radios.length,3);
  assert.ok(radios.every(input=>input.type==='radio'&&input.name==='ver-ptr-1'));
  assert.equal(cardOf('포인터 ptr-2').querySelectorAll('input').length,0,'closed panels have no radios until opened');
  assert.deepEqual(radios.map(input=>input.checked),[false,true,false],'the pinned version is preselected');
  assert.match(p1.textContent,/항상 최신 승인 버전 \(권장\)/);
  assert.match(p1.textContent,/버전 1\.1\.0 · .* · 파일 4개/);
  radios[0].checked=true;radios[1].checked=false;
  await button(p1,'적용').onclick();await settle();
  assert.deepEqual(vp.state.versionPosts,[{follow:'latest'}]);
  assert.match(vp.ids.get('notice').textContent,/버전 설정을 바꿨습니다\./);
  // choosing a version posts the pin
  await button(cardOf('포인터 ptr-1'),'버전 관리').onclick();await settle();
  const again=cardOf('포인터 ptr-1').querySelectorAll('input');
  again[2].checked=true;again[1].checked=false;
  await button(cardOf('포인터 ptr-1'),'적용').onclick();await settle();
  assert.deepEqual(vp.state.versionPosts.at(-1),{pin:'1.1.0'});
  // no approved versions: a message and no apply button
  vp.state.ptrVersions=[];
  const closed=cardOf('포인터 ptr-1');
  await button(closed,'버전 관리').onclick();await settle();
  assert.match(closed.textContent,/선택할 수 있는 승인 버전이 없습니다\./);
  assert.equal(closed.querySelectorAll('button').some(item=>item.textContent==='적용'),false);
  console.log(JSON.stringify({gameSharingUi:'ok',checks:20}));
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
