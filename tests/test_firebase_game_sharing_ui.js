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
  const ids=new Map(),calls=[];
  for(const id of ['notice','dashboard','game-usage','controls','games','catalog','installed','share-publish','shared-games','share-detail','my-shares','share-search','submission-form','my-submissions','submission-detail','submission-review-section','review-submissions','share-report-review-section','share-report-review']){
    ids.set(id,new Element('div'));
  }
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
  const document={
    body,
    createElement:tag=>new Element(tag),
    getElementById:id=>ids.get(id)||null,
  };
  const fetch=async(url,options={})=>{
    const parsed=new URL(url,'https://school.test');
    const action=parsed.pathname;
    const data=options.body?JSON.parse(options.body):undefined;
    calls.push({action,data});
    if(action==='/api/essay/session')return {ok:true,status:200,json:async()=>state.session};
    if(action==='/api/essay/classes')return {ok:true,status:200,json:async()=>state.classes};
    if(action==='/api/games/usage')return {ok:true,status:200,json:async()=>state.usage};
    if(action==='/api/games/catalog')return {ok:true,status:200,json:async()=>({catalog:state.catalog})};
    if(action==='/api/games/status')return {ok:true,status:200,json:async()=>state.status};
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
    location:{origin:'https://school.test',protocol:'https:',hostname:'school.test',pathname:'/cloud-games.html'},
    window:{confirm:()=>true},
    fetch,setTimeout,clearTimeout,
  });
  context.window=Object.assign(context.window,{addEventListener(){},removeEventListener(){}});
  return {context,ids,calls,state};
}

function button(root,label){const found=root.querySelectorAll('button').find(item=>item.textContent===label);assert.ok(found,'Missing button '+label);return found;}

(async()=>{
  const h=harness();
  vm.runInContext(fs.readFileSync(path.join(root,'cloud/site/cloud-games.js'),'utf8'),h.context,{filename:'cloud-games.js'});
  await settle();

  const usage=h.ids.get('game-usage');
  assert.match(usage.textContent,/2\.0 KB/);
  assert.match(usage.textContent,/250\.0 MB/);
  assert.match(usage.textContent,/오늘\(UTC\) 다운로드/);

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
  await button(publish,'선택한 게임을 자료실에 게시').click();await settle();
  const publishCall=h.calls.find(call=>call.action==='/api/games/shares/publish');
  assert.deepEqual(publishCall.data,{module_id:'install-catalog-1',rights_confirmed:true,privacy_reviewed:true});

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
  const approveCall=h.calls.find(call=>call.action==='/api/games/submissions/sub-pending/approve');
  assert.ok(approveCall);
  assert.match(submissionDetail.textContent,/승인됨/);
  assert.match(submissionDetail.textContent,/승인 철회/);

  const reportSection=h.ids.get('share-report-review-section');
  const reportGrid=h.ids.get('share-report-review');
  assert.equal(reportSection.hidden,false,'server-confirmed reviewer sees the share-report queue');
  assert.match(reportGrid.textContent,/합성 신고 사유/);
  await button(reportGrid,'게시 중단으로 처리').click();await settle();
  const reviewReportCall=h.calls.find(call=>call.action==='/api/games/reports/report-open/review');
  assert.ok(reviewReportCall);assert.deepEqual(reviewReportCall.data,{decision:'withdrawn',note:''});
  assert.match(h.ids.get('notice').textContent,/신고 검토와 게시 중단/);

  const general=harness({reviewer:false});
  vm.runInContext(fs.readFileSync(path.join(root,'cloud/site/cloud-games.js'),'utf8'),general.context,{filename:'cloud-games.js'});
  await settle();
  assert.equal(general.ids.get('submission-review-section').hidden,true,'non-reviewers do not get a review console');
  assert.equal(general.ids.get('share-report-review-section').hidden,true,'non-reviewers do not get a share-report console');
  assert.ok(general.ids.get('submission-form').querySelector('#gameSubmissionFile'));
  assert.equal(general.calls.some(call=>call.action==='/api/games/submissions/review'),false);
  console.log(JSON.stringify({gameSharingUi:'ok',checks:14}));
})().catch(error=>{console.error(error.stack);process.exitCode=1;});
