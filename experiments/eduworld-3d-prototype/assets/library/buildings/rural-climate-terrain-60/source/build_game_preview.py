"""Build a synthetic offline ground exhibit using the existing production preview packager."""
from pathlib import Path
import importlib.util
import json

ROOT=Path(__file__).resolve().parents[1]
GAME=ROOT.parents[3]
spec=importlib.util.spec_from_file_location('entry_packager',GAME/'tools/package_entry_preview.py')
package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
package.CATALOG_SCRIPT=r"""
const fs=require('node:fs'),S=require('./src/spaces.js'),A=require('./src/assets.js'),L=require('./src/lessons.js'),M=require('./src/map.js');
const rows=JSON.parse(fs.readFileSync('assets/library/buildings/rural-climate-terrain-60/manifest.json','utf8')).assets;
let lesson=L.defaultLesson();lesson.title='농촌·기후·지형 주거 60종 · 육상 출입 전시';lesson.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0};lesson.assets=[];lesson.features=[];
const spots=[];for(let z=-102;z<=102;z+=12)for(let x=-102;x<=102;x+=12)if(Math.hypot(x,z)>=14)spots.push({x,z});spots.sort((a,b)=>Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z)||a.z-b.z||a.x-b.x);
for(const row of rows){
 const model=A.list().find(a=>a.sourceAssetId===row.assetId);if(!model)throw Error('RURAL_CATALOG_MISSING:'+row.assetId);
 let placed=false;
 for(const point of spots){const asset={id:'rural-'+row.number,assetId:model.id,type:'building',...point,rotation:0,scale:.6};
  try{const next=L.validate({...lesson,assets:[...lesson.assets,asset]});next.interiorsVersion=1;next.interiors=S.connect(next,L.worldFor(next),asset.id);lesson=L.validate(next);placed=true;break;}catch(e){if(!/ASSET|INTERIOR/.test(e.message))throw e;}}
 if(!placed)throw Error('RURAL_EXHIBIT_NO_SPACE:'+row.name);
}
const files=[...new Set([...lesson.interiors.bindings.flatMap(b=>[S.PROFILES[b.profileId].glb,A.get(lesson.assets.find(a=>a.id===b.instanceId).assetId).glb.url]),...Object.values(S.PROFILES).filter(p=>p.assetId).flatMap(p=>[p.glb,A.get(p.assetId).glb.url])])];
process.stdout.write(JSON.stringify({lesson,files,assets:A.list().filter(a=>a.glb&&files.includes(a.glb.url))}));
"""
target=package.build(ROOT)
page=target.read_text(encoding='utf-8').replace('실내 출입 3종 체험','농촌 주거 60종 · 육상 체험').replace('3종의 건물과 실내가 내장되어 있습니다.','농촌·기후·지형 주거 60종을 육상에 전시합니다. 건물 출입에서 선택 입구 체험을 누르세요. 수상·급경사·지하 배치 동작은 이 지도에 포함하지 않습니다.')
final=ROOT/'entry-preview.html';final.write_text(page,encoding='utf-8');target.unlink()
manifest=ROOT/'entry-preview-manifest.json';data=json.loads(manifest.read_text(encoding='utf-8'));data['scope']='synthetic ground exhibit; not special-environment placement support';manifest.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
print(final)
