from pathlib import Path
import importlib.util,json
OUT=Path(__file__).resolve().parents[1];GAME=OUT.parents[3]
spec=importlib.util.spec_from_file_location('facility_entry_packager',GAME/'tools/package_entry_preview.py');package=importlib.util.module_from_spec(spec);spec.loader.exec_module(package)
labels={'industry':'산업·제작','marine':'해양·항만','healthcare':'의료·돌봄','science':'과학·환경','transport':'교통'}
for field in ['industry','marine','healthcare','science','transport']:
 package.CATALOG_SCRIPT=r'''
const fs=require('node:fs'),S=require('./src/spaces.js'),A=require('./src/assets.js'),L=require('./src/lessons.js'),M=require('./src/map.js');
const rows=JSON.parse(fs.readFileSync('assets/library/buildings/facility-expansion-20261027/manifest.json','utf8')).assets.filter(r=>r.family==='FIELD');
let lesson=L.defaultLesson();lesson.title=rows[0].field+' · 합성 지상 전시';lesson.map={...M.defaults(),shape:'rectangle',relief:'flat',elevation:0};lesson.assets=[];lesson.features=[];
const spots=[];for(let z=-102;z<=102;z+=12)for(let x=-102;x<=102;x+=12)if(Math.hypot(x,z)>=14)spots.push({x,z});spots.sort((a,b)=>Math.hypot(a.x,a.z)-Math.hypot(b.x,b.z)||a.z-b.z||a.x-b.x);
for(const row of rows){const model=A.list().find(a=>a.sourceAssetId===row.assetId);if(!model)throw Error('FACILITY_MISSING:'+row.assetId);let placed=false;
 for(const point of spots){const asset={id:'facility-'+row.researchId.toLowerCase(),assetId:model.id,type:model.category==='building'?'building':'prop',...point,rotation:0,scale:.4};
  try{let next=L.validate({...lesson,assets:[...lesson.assets,asset]});if(model.category==='building'){next.interiorsVersion=1;next.interiors=S.connect(next,L.worldFor(next),asset.id)}lesson=L.validate(next);placed=true;break}catch(e){if(!/ASSET|INTERIOR/.test(e.message))throw e}}
 if(!placed)throw Error('FACILITY_EXHIBIT_NO_SPACE:'+row.name);
}
const files=[...new Set([...lesson.assets.map(a=>A.get(a.assetId).glb.url),...lesson.interiors.bindings.map(b=>S.PROFILES[b.profileId].glb),...Object.values(S.PROFILES).filter(p=>p.assetId).flatMap(p=>[p.glb,A.get(p.assetId).glb.url])])];
process.stdout.write(JSON.stringify({lesson,files,assets:A.list().filter(a=>a.glb&&files.includes(a.glb.url))}));
'''.replace('FIELD',field)
 target=package.build(OUT);page=target.read_text(encoding='utf-8').replace('실내 출입 3종 체험',labels[field]+' · 공통 단층 출입').replace('3종의 건물과 실내가 내장되어 있습니다.','시설 모델을0.4배로 육상 전시합니다. 건물은 기존 공통 단층 실내로 전환합니다. 실내 모듈과 옥외 설비는 정적 소품이며 운영·작동 기능을 포함하지 않습니다.')
 final=OUT/('entry-'+field+'.html');final.write_text(page,encoding='utf-8');target.unlink();p=OUT/'entry-preview-manifest.json';doc=json.loads(p.read_text(encoding='utf-8'));doc['field']=field;doc['scope']='Static fixtures at placement scale0.4; only buildings connect to shared single-floor interiors';(OUT/('entry-'+field+'-manifest.json')).write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8');p.unlink();print(field,flush=True)
