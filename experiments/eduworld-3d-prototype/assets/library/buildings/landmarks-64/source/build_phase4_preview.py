"""Build a separate 10-landmark phase4 offline map; retain the existing 8-model demo."""
import importlib.util
from build_phase4 import OUT,GAME
spec=importlib.util.spec_from_file_location('phase4_preview_packager',GAME/'tools/package_entry_preview.py');pack=importlib.util.module_from_spec(spec);spec.loader.exec_module(pack)
pack.CATALOG_SCRIPT=r'''
const fs=require('node:fs'),A=require('./src/assets.js'),S=require('./src/spaces.js');
const lesson=JSON.parse(fs.readFileSync('assets/library/buildings/landmarks-64/phase4-lesson.json','utf8'));
const files=[...new Set([...lesson.assets.map(a=>A.get(a.assetId).glb.url),...lesson.interiors.bindings.map(b=>S.PROFILES[b.profileId].glb),...Object.values(S.PROFILES).filter(p=>p.assetId).flatMap(p=>[p.glb,A.get(p.assetId).glb.url])])];
process.stdout.write(JSON.stringify({lesson,files,assets:A.list().filter(a=>a.glb&&files.includes(a.glb.url))}));
'''
# The legacy builder writes a common manifest name; keep its original 8-model
# evidence and restore it after using the proven packager for this new exhibit.
original=OUT/'entry-preview-manifest.json';saved=original.read_bytes()if original.exists()else None
target=pack.build(OUT);page=target.read_text(encoding='utf-8').replace('실내 출입 3종 체험','랜드마크4차10종 체험').replace('3종의 건물과 실내가 내장되어 있습니다.','랜드마크4차10종과 공통 실내10개 연결이 내장되어 있습니다. 10개 모두 지상에서 공통 단층 실내로 전환합니다. 상층 이동은 포함하지 않습니다.')
(OUT/'phase4-entry-preview.html').write_text(page,encoding='utf-8');target.unlink()
(OUT/'phase4-entry-manifest.json').write_bytes(original.read_bytes())
if saved is not None:original.write_bytes(saved)
print(OUT/'phase4-entry-preview.html')
