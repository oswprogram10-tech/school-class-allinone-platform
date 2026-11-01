"""Reuse existing offline map-lab preview with the synthetic eight-building lesson."""
from pathlib import Path
import importlib.util

OUT=Path(__file__).resolve().parents[1]
GAME=OUT.parents[3]
spec=importlib.util.spec_from_file_location('landmark_preview_packager',GAME/'tools/package_entry_preview.py')
pack=importlib.util.module_from_spec(spec);spec.loader.exec_module(pack)
pack.CATALOG_SCRIPT=r'''
const fs=require('node:fs'),A=require('./src/assets.js'),S=require('./src/spaces.js');
const lesson=JSON.parse(fs.readFileSync('assets/library/buildings/landmarks-64/pilot-lesson.json','utf8'));
const files=[...new Set([...lesson.assets.map(a=>A.get(a.assetId).glb.url),...lesson.interiors.bindings.map(b=>S.PROFILES[b.profileId].glb),...Object.values(S.PROFILES).filter(p=>p.assetId).flatMap(p=>[p.glb,A.get(p.assetId).glb.url])])];
process.stdout.write(JSON.stringify({lesson,files,assets:A.list().filter(a=>a.glb&&files.includes(a.glb.url))}));
'''
target=pack.build(OUT)
page=target.read_text(encoding='utf-8').replace('실내 출입 3종 체험','랜드마크 8종 체험').replace('3종의 건물과 실내가 내장되어 있습니다.','랜드마크 8종과 공통 실내가 내장되어 있습니다. 경회루를 선택해 입구 체험을 열면 계단을 따라 마루로 오르내릴 수 있습니다. 에펠탑·숭례문은 열린 전시형입니다.')
(OUT/'entry-preview.html').write_text(page,encoding='utf-8')
target.unlink()
print(OUT/'entry-preview.html')
