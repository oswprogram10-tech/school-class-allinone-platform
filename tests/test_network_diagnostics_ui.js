'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

class Element {
  constructor(tag,text='',props={}) { this.tag=tag;this.textContent=text;this.children=[];this.disabled=false;this.value='';Object.assign(this,props); }
  append(...nodes){this.children.push(...nodes);}
  replaceChildren(...nodes){this.children=[...nodes];}
}
function walk(node){return [node,...node.children.flatMap(walk)];}

(async()=>{
  const calls=[],qr=[],saved=[],storage=new Map();
  const reports=['pc','phone'].map((device_type,index)=>({device:index+1,device_type,reported:true,
    results:Object.fromEntries(['health','ready','api'].map(name=>[name,{count:3,failures:0,samples_ms:[12,13,14]}]))}));
  const context={
    el:(tag,text,props)=>new Element(tag,text??'',props??{}),
    add:(parent,...nodes)=>{parent.append(...nodes);return parent;},
    empty:(parent,text)=>parent.append(new Element('p',text)),
    helpNote:(parent,short,long)=>{parent.append(new Element('p',short));if(long)parent.append(new Element('p',long));},
    card:(parent,title)=>{const section=new Element('section');section.append(new Element('h2',title));parent.append(section);return section;},
    field:(parent,label,name,value,type)=>{const input=new Element(type==='number'?'input':'input','',{name,type,value});parent.append(new Element('label',label,{children:[input]}));return input;},
    button:(label,action)=>new Element('button',label,{onclick:action}),
    api:async(path,payload)=>{calls.push({path,payload});if(path==='network-test-create')return {run_id:'synthetic-run-id',join_token:'t'.repeat(43),start_at:new Date(Date.now()+90000).toISOString(),expires_at:new Date(Date.now()+900000).toISOString()};if(path.startsWith('network-test-status'))return {run_id:'synthetic-run-id',state:'complete',participant_count:2,max_devices:2,reports,start_at:new Date().toISOString(),expires_at:new Date(Date.now()+900000).toISOString()};if(path==='network-test-close')return {closed:true,deleted_reports:2};throw Error('unexpected API '+path);},
    confirm:()=>true,appConfirm:async()=>true,appAlert(){},appPrompt:async(_m,o)=>o?.value??'',location:{origin:'https://example.invalid'},URL,URLSearchParams,Date,
    sessionStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)},
    setInterval:()=>1,clearInterval:()=>{},QRCode:class{constructor(node,options){qr.push(options.text);node.append(new Element('canvas'));}},
  };
  vm.runInNewContext(fs.readFileSync('cloud/site/cloud-network-diagnostics-ui.js','utf8'),context);
  const parent=new Element('main'),networkName={value:'교실 Wi-Fi'};
  await context.cloudNetworkDiagnosticsPanel(parent,result=>saved.push(result),networkName);
  const nodes=walk(parent),target=nodes.find(node=>node.name==='networkDiagnosticTarget');target.value='2';
  const wifiConfirmed=nodes.find(node=>node.name==='networkDiagnosticWifiConfirmed');
  const start=nodes.find(node=>node.textContent==='QR 시험 만들기');
  const close=nodes.find(node=>node.textContent==='시험 종료 · 결과 삭제');
  await assert.rejects(start.onclick(),/학교 Wi-Fi에 연결되었는지 확인/);
  assert.equal(calls.length,0);
  wifiConfirmed.checked=true;
  await start.onclick();
  assert.equal(calls[0].path,'network-test-create');
  assert.match(qr[0],/network-diagnostic\.html#run=/);
  assert.match(qr[0],/token=/);
  assert.equal(saved[0].status,'passed');assert.equal(saved[0].tested_devices,2);
  assert.ok(walk(parent).some(node=>String(node.textContent).includes('실제 참여 2/2대')));
  assert.ok(storage.has('thinkgrow.networkDiagnostics'));
  const recoveredParent=new Element('main'),recoveredQr=[];
  const recoveredContext={...context,QRCode:class{constructor(node,options){recoveredQr.push(options.text);node.append(new Element('canvas'));}}};
  vm.runInNewContext(fs.readFileSync('cloud/site/cloud-network-diagnostics-ui.js','utf8'),recoveredContext);
  await recoveredContext.cloudNetworkDiagnosticsPanel(recoveredParent,()=>{},networkName);
  assert.match(recoveredQr[0],/network-diagnostic\.html#run=/);
  assert.ok(walk(recoveredParent).some(node=>String(node.textContent).includes('실제 참여 2/2대')));
  await close.onclick();
  assert.equal(calls.at(-1).path,'network-test-close');
  assert.ok(walk(parent).some(node=>String(node.textContent).includes('임시 결과 2건 삭제 완료')));
  assert.equal(storage.has('thinkgrow.networkDiagnostics'),false);
  console.log('network diagnostic settings UI: passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
