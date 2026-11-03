"""Offline synthetic entry exhibit using the current production map/entry code."""
from pathlib import Path
import importlib.util,json
ROOT=Path(__file__).resolve().parents[1];GAME=ROOT.parents[3]
spec=importlib.util.spec_from_file_location('entry_packager',GAME/'tools/package_entry_preview.py');package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
package.CATALOG_SCRIPT=r"""
const fs=require('node:fs'),S=require('./src/spaces.js'),A=require('./src/assets.js'),L=require('./src/lessons.js'),M=require('./src/map.js');
const rows=JSON.parse(fs.readFileSync('assets/library/buildings/urban-housing-134/manifest.json','utf8')).assets;
let lesson=L.defaultLesson();lesson.title='도시 주거134종 · 공통 단층 출입 전시';lesson.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0};lesson.assets=[];lesson.features=[];
const spots=[];for(let z=-102;z<=102;z+=12)for(let x=-102;x<=102;x+=12)if(Math.hypot(x,z)>=14)spots.push({x,z});spots.sort((a,b)=>Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z)||a.z-b.z||a.x-b.x);
for(const row of rows){const model=A.list().find(a=>a.sourceAssetId===row.assetId);if(!model)throw Error('URBAN_CATALOG_MISSING:'+row.assetId);let placed=false;
 for(const point of spots){const asset={id:'urban-'+row.number,assetId:model.id,type:'building',...point,rotation:0,scale:.4};
  try{const next=L.validate({...lesson,assets:[...lesson.assets,asset]});next.interiorsVersion=1;next.interiors=S.connect(next,L.worldFor(next),asset.id);lesson=L.validate(next);placed=true;break;}catch(e){if(!/ASSET|INTERIOR/.test(e.message))throw e;}}
 if(!placed)throw Error('URBAN_EXHIBIT_NO_SPACE:'+row.name);
}
const files=[...new Set([...lesson.interiors.bindings.flatMap(b=>[S.PROFILES[b.profileId].glb,A.get(lesson.assets.find(a=>a.id===b.instanceId).assetId).glb.url]),...Object.values(S.PROFILES).filter(p=>p.assetId).flatMap(p=>[p.glb,A.get(p.assetId).glb.url])])];
process.stdout.write(JSON.stringify({lesson,files,assets:A.list().filter(a=>a.glb&&files.includes(a.glb.url))}));
"""
target=package.build(ROOT)
page=target.read_text(encoding='utf-8').replace('실내 출입 3종 체험','도시 주거134종 · 공통 단층 출입').replace('3종의 건물과 실내가 내장되어 있습니다.','도시 주거134종을 0.4배 축척으로 육상 전시합니다. 원본 게임단위는 변경하지 않았습니다. 건물 출입에서 선택 입구 체험을 누르세요. 외관 계단 보행·다층 실내 이동은 포함하지 않습니다.')
final=ROOT/'entry-preview.html';final.write_text(page,encoding='utf-8');target.unlink()
p=ROOT/'entry-preview-manifest.json';d=json.loads(p.read_text(encoding='utf-8'));d['scope']='134 exterior models at placement scale 0.4; shared single-storey home/courtyard interior only';p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8');print(final)
