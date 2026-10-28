'use strict';
// Exercise the table's actual filtering code with a small synthetic DOM.
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
const root=path.resolve(__dirname),doc=JSON.parse(fs.readFileSync(path.join(root,'plan.json'),'utf8'));
const source=JSON.parse(fs.readFileSync(path.resolve(root,'../../expansion-160/manifest.json'),'utf8'));
const old=JSON.parse(fs.readFileSync(path.resolve(root,'../../manifest.json'),'utf8'));
assert.equal(doc.assetsPlan.length,172);assert.equal(source.assets.length,160);assert.equal(old.assets.length,12);
assert.deepEqual(new Set(doc.assetsPlan.map(x=>x.assetId)),new Set([...source.assets,...old.assets].map(x=>x.assetId)));
assert.equal(new Set(doc.assetsPlan.filter(r=>r.kind==='확장 160유형').map(r=>r.number)).size,160);
for(const r of doc.assetsPlan){assert(fs.statSync(path.resolve(root,r.preview)).isFile());assert(fs.statSync(path.resolve(root,r.glb)).isFile());}
const page=fs.readFileSync(path.join(root,'index.html'),'utf8');const script=page.match(/<script>([\s\S]*)<\/script>/)[1];
const elements=Object.fromEntries(['q','group','kind','count','rows'].map(id=>[id,{value:['group','kind'].includes(id)?'all':'',textContent:'',innerHTML:''}]));
const context={document:{querySelector:q=>elements[q.slice(1)]}};vm.runInNewContext(script,context,{timeout:3000});
assert.equal(elements.count.textContent,'172개');assert.equal((elements.rows.innerHTML.match(/<tr>/g)||[]).length,172);
elements.kind.value='기존 모델';elements.kind.onchange();assert.equal(elements.count.textContent,'12개');
elements.kind.value='확장 160유형';elements.kind.onchange();assert.equal(elements.count.textContent,'160개');
elements.kind.value='all';elements.group.value='해양 포유동물';elements.group.onchange();assert.equal(elements.count.textContent,'8개');
elements.group.value='all';elements.q.value='ew3d-a160-axolotl-001-v1';elements.q.oninput();assert.equal(elements.count.textContent,'1개');assert(elements.rows.innerHTML.includes('아홀로틀'));
console.log(JSON.stringify({passed:true,models:172,types:160,legacy:12,allFileLinks:172,filters:'all / legacy / expansion / group / assetId'}));
