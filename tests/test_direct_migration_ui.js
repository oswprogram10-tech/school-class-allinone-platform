'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const ROOT=path.resolve(__dirname,'..');
class Node {
  constructor(tag,text=''){this.tagName=tag;this.textContent=text;this.children=[];this.value='';this.style={};this.dataset={};this.checked=false;this.disabled=false;}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=items;}
  setAttribute(name,value){this[name]=value;}
  showModal(){this.open=true;}
  close(){this.open=false;}
  remove(){}
  addEventListener(){}
  set innerHTML(_value){throw new Error('Unsafe HTML insertion');}
}
function all(root){return [root,...root.children.flatMap(child=>child instanceof Node?all(child):[])];}
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function environment(fetch,search=''){
  const body=new Node('body'),content=new Node('section'),notice=new Node('p');body.append(content,notice);
  const document={body,createElement:tag=>new Node(tag),createTextNode:text=>new Node('#text',text),getElementById:id=>id==='content'?content:notice};
  const window={};return {body,content,notice,window,document,context:vm.createContext({window,document,fetch,location:{search},URLSearchParams,console})};
}
test('direct wizard requires both confirmations, never auto-links same-name students, and keeps transfer credentials out of browser payloads',async()=>{
  const calls=[];
  const env=environment(async(url,options)=>{
    const action=url.split('direct-migration-')[1],payload=JSON.parse(options.body);calls.push({action,payload});
    const results={list:{snapshots:[]},start:{snapshot_id:'a'.repeat(48),approval_url:'https://schoolclassscorecheck.web.app/migration-connect.html?pair_id=public',verification_code:'1234ABCD'},
      poll:{status:'connected'},status:{status:'uploading'},choices:{classes:[{id:'existing',name:'합성 기존 학급'}],students:[{id:'remote',name:'<img onerror=alert(1)>',number:'1'}],source_students:[{source_id:'source',name:'<img onerror=alert(1)>',number:'1'}]},
      'upload-next':{status:'uploaded'},preview:{preview_hash:'hash',counts:{students:1},attachment_bytes:0,warnings:[]},confirm:{status:'running'},
      step:{status:'review',cursor:1,total:1,counts:{students:1},review_url:'https://schoolclassscorecheck.web.app/migration-connect.html?job_id=public'}};
    return {ok:true,json:async()=>results[action]};
  });
  vm.runInContext(fs.readFileSync(path.join(ROOT,'학생용_프로그램/direct-migration-ui.js'),'utf8'),env.context);
  env.window.ThinkGrowDirectMigration.open('local');await tick();
  const find=text=>all(env.body).find(node=>node.tagName==='button'&&node.textContent===text);
  await find('새 이관 시작').onclick();assert.equal(calls.some(call=>call.action==='start'),false);
  all(env.body).find(node=>node.type==='checkbox').checked=true;
  await find('새 이관 시작').onclick();await find('승인 확인').onclick();
  const selects=all(env.body).filter(node=>node.tagName==='select');selects[0].value='existing';await selects[0].onchange();
  const studentSelect=all(env.body).filter(node=>node.tagName==='select')[1];assert.equal(studentSelect.value,'');
  await find('자료 검사·미리보기').onclick();assert.equal(calls.some(call=>call.action==='preview'),false);
  studentSelect.value='remote';all(env.body).find(node=>node.type==='checkbox').checked=true;
  await find('자료 검사·미리보기').onclick();await find('확인 후 이관 실행').onclick();
  assert.equal(calls.some(call=>call.action==='confirm'),false);
  all(env.body).find(node=>node.type==='checkbox').checked=true;
  await find('확인 후 이관 실행').onclick();assert.ok(find('PC 임시 이관본 삭제'));
  assert.ok(calls.some(call=>call.action==='confirm'));
  assert.ok(!JSON.stringify(calls).match(/access_token|verifier|password/));
});
test('online approval remains disabled for a student session',async()=>{
  const env=environment(async()=>({ok:true,json:async()=>({role:'student',name:'합성 학생'})}),'?pair_id=public');
  vm.runInContext(fs.readFileSync(path.join(ROOT,'cloud/site/migration-connect.js'),'utf8'),env.context);await tick();
  assert.equal(all(env.body).find(node=>node.tagName==='button').disabled,true);
  assert.match(env.notice.textContent,/교사 로그인/);
});
test('online approval identifies the teacher and submits only the public pairing identifier and comparison code',async()=>{
  const calls=[];
  const env=environment(async(url,options)=>{calls.push({url,payload:options.body&&JSON.parse(options.body)});return {ok:true,json:async()=>url.endsWith('/session')?{role:'teacher',name:'합성 교사',login:'synthetic@example.invalid'}:{status:'approved'}};},'?pair_id=public');
  vm.runInContext(fs.readFileSync(path.join(ROOT,'cloud/site/migration-connect.js'),'utf8'),env.context);await tick();
  const button=all(env.body).find(node=>node.tagName==='button');assert.equal(button.disabled,false);
  all(env.body).find(node=>node.tagName==='input').value='  abcd1234  ';await button.onclick();
  assert.equal(calls[1].payload.verification_code,'ABCD1234');assert.equal(calls[1].payload.pair_id,'public');
  assert.match(env.notice.textContent,/승인했습니다/);
});
