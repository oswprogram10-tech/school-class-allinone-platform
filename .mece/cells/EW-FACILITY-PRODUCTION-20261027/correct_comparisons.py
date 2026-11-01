from pathlib import Path
import json
PROJECT=Path(__file__).resolve().parents[3];GAME=PROJECT/'experiments/eduworld-3d-prototype';OUT=GAME/'assets/library/buildings/facility-expansion-20261027'
d=json.loads((GAME/'assets/asset-catalog.json').read_text(encoding='utf-8'));assets=[dict(zip(d['fields'],x))for x in d['assets']]
plan=json.loads((OUT/'production-plan.json').read_text(encoding='utf-8'));history=PROJECT/'.mece/runs/EW-FACILITY-PRODUCTION-20261027/comparison-corrections.json';corrections=json.loads(history.read_text(encoding='utf-8'))if history.exists()else[]
urban={222:'supported-home-002',231:'senior-care-001',232:'senior-care-001',233:'senior-care-002',234:'supported-home-001',235:'supported-home-002',236:'supported-home-003'}
for r in plan['types']:
 number=int(r['id'][3:]);target='ew3d-bld-ind-papermill-001'if 21<=number<=30 else 'ew3d-bld-ind-dairy-001'if 61<=number<=70 else 'ew3d-bld-res-urban-'+urban[number]+'-v1'if number in urban else None
 if target:
  a=next(a for a in assets if a['assetId']==target);previous=r['nearestExisting']
  if previous['assetId']==target:continue
  near={k:a[k]for k in ['name','id','assetId','path']};r['nearestExisting']=near;r['comparisonCorrection']='최신 도시주거134종과 재대조. 돌봄/훈련 보강형으로 유지하며 신규 주거유형으로 합산하지 않는다.'if number in urban else '이전 부분문자열 자동매칭을 실제 산업용 GLB 비교물로 정정. 대표 비교물이며 유일한 최근접 형태라는 뜻은 아니다.'
  r['difference']=r['difference'].replace(previous['name'].split(' · ')[0],near['name']);file=GAME/r['plannedPath'];p=file.with_suffix('.asset.json')
  if p.exists():meta=json.loads(p.read_text(encoding='utf-8'));meta['comparison']=near;meta['differences']=r['difference'];meta['comparisonCorrection']=r['comparisonCorrection'];p.write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
  corrections.append({'id':r['id'],'prior':previous,'corrected':near})
(OUT/'production-plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
(PROJECT/'.mece/runs/EW-FACILITY-PRODUCTION-20261027/comparison-corrections.json').write_text(json.dumps(corrections,ensure_ascii=False,indent=2),encoding='utf-8')
print('Corrected comparison rows',len(corrections))
