"""Read exported GLBs back for three views, fixed-scale sheets and offline local gallery."""
from pathlib import Path
import sys,json,math,struct,html,importlib.util,collections,concurrent.futures,os
import numpy as np
from PIL import Image,ImageDraw
from build_facilities import OUT,GAME,PROJECT,RUN,House,P,render,font

def read_model(file):
 raw=Path(file).read_bytes();size=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+size]);binary=raw[28+size:]
 def acc(idx):
  a=doc['accessors'][idx];v=doc['bufferViews'][a['bufferView']];n={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']];dtype={5126:'<f4',5123:'<u2',5125:'<u4',5121:'u1'}[a['componentType']];off=v.get('byteOffset',0)+a.get('byteOffset',0)
  if v.get('byteStride'):
   return np.ndarray((a['count'],n),dtype=dtype,buffer=binary,offset=off,strides=(v['byteStride'],np.dtype(dtype).itemsize)).copy()
  return np.frombuffer(binary,dtype=dtype,count=a['count']*n,offset=off).reshape(a['count'],n)
 h=House()
 for m in doc['meshes']:
  for pr in m['primitives']:
   pos=acc(pr['attributes']['POSITION']);cols=acc(pr['attributes']['COLOR_0']) if 'COLOR_0'in pr['attributes'] else None;ix=acc(pr['indices']).reshape(-1,3);material=pr.get('material',0)
   for tri in ix:
    color=tuple(map(float,cols[tri[0]])) if cols is not None else tuple(doc['materials'][material].get('pbrMetallicRoughness',{}).get('baseColorFactor',[.7,.7,.7,1]))
    h.mesh.add_tri(material,*(tuple(map(float,pos[i]))for i in tri),color)
 return h

def scale_image(h,file,size=360,scale=20):
 render(h,file,size,yaw=0,pitch=0,fixed_scale=scale)
 points=np.array([a for ts in h.mesh.tris.values()for t in ts for a in t[:3]]);mid=(points.min(0)+points.max(0))/2
 baseline=size*.51+mid[1]*scale
 im=Image.open(file).convert('RGB');out=Image.new('RGB',(size,size),'#f0ede4');out.paste(im,(0,round(size*.86-baseline)))
 draw=ImageDraw.Draw(out);draw.line((8,size*.86+1,size-8,size*.86+1),fill='#b4b8af');out.save(file)

def views(r):
 h=read_model(OUT/r['glb'])
 for key,yaw,pitch in [('preview',-.62,.62),('frontPreview',0,.08),('sidePreview',math.pi/2,.08)]:render(h,OUT/r[key],420,yaw=yaw,pitch=pitch)
 file=OUT/'scale'/f"{r['researchId']}.png";file.parent.mkdir(exist_ok=True);scale_image(h,file)
 return r['researchId']

def publish(rows):
 spec=importlib.util.spec_from_file_location('facility_rural_gallery',OUT.parent/'rural-climate-terrain-60/source/build_rural.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod.ROOT=OUT
 families=list(dict.fromkeys((r['family'],r['field']) for r in rows));mod.GROUPS=[(s,n,[])for s,n in families]
 mod.gallery([{**r,'rearPreview':r['sidePreview'],'placement':{'runtime':'ground-supported' if r['catalogueCategory']=='building' else 'static-display'}}for r in rows])
 file=OUT/'gallery.html';doc=file.read_text(encoding='utf-8');start=doc.index('<header>');end=doc.index('<main>')
 options=''.join(f'<option value="{s}">{n} · {sum(r["family"]==s for r in rows)}개</option>'for s,n in families)
 header=f'''<header><h1>다섯 분야 시설 · 독립 모델 {len(rows)}개</h1><p>원안430 + 신규보충121 = 계획551개 중 배치세트121개는 별도 승인 대기입니다. 이 갤러리에는 건물·실내모듈·고정설비를 구분해 우선 제작한430개가 있습니다.</p><p>밝은 불투명 저폴리곤 · 게임단위원값 · 단일 독립 건물/설비/모듈. 공장·연구동은 전용 장비가 보이는 개방 서비스 베이로 표현했습니다. 실내모듈은 지붕 없는 관찰형 공간입니다. 기계 작동·생산·치료·하역·교량통행·층간이동은 구현하지 않았습니다.</p><p><a href="production-plan.md">세트 구성·원안 대응 계획</a> · <a href="original-plan-mapping.json">551행 대응표</a> · <a href="scale-index.html">실제 GLB 동일 축척</a> · <a href="manifest.json">430개 사양</a> · <a href="README.md">범위·제한</a></p><input id="q" placeholder="이름·형태 검색" aria-label="검색"><select id="g" aria-label="분야"><option value="all">모든 분야</option>{options}</select> <span id="count">{len(rows)}개</span></header>'''
 doc=doc[:start]+header+doc[end:];doc=doc.replace('농촌·기후·지형 주거 60종','시설 독립 모델430개')
 start=doc.index('<main>');end=doc.index('</main>')+7;cards=[]
 for r in rows:
  dims=r['dimensions'];status='지상 포털 → 공통 단층 실내' if r['catalogueCategory']=='building' else '실내 소품 분류 · 정적 모듈' if r['catalogueCategory']=='interior-module' else '거리 시설물 분류 · 고정 설비'
  cards.append(f'''<article data-family="{r['family']}" data-search="{html.escape(r['name']+' '+r['features']+' '+r['assetUnit'])}"><img loading="lazy" src="{r['preview']}" alt="{html.escape(r['name'])}"><section><small>{r['researchId']} · {r['field']} · {r['assetUnit']}</small><h2>{html.escape(r['name'])}</h2><p>{html.escape(r['features'])}</p><p class="status">{status}</p><small>{dims['width']:.2f} × {dims['depth']:.2f} × {dims['height']:.2f} 단위 · {r['triangles']:,}면</small><p><button data-view="{r['number']-1}">3D 보기</button> <a href="{r['glb']}" download>GLB</a> · <a href="{r['frontPreview']}">정면</a> · <a href="{r['sidePreview']}">측면</a> · <a href="{r['glb'].replace('.glb','.asset.json')}">사양</a></p></section></article>''')
 file.write_text(doc[:start]+'<main>'+''.join(cards)+'</main>'+doc[end:],encoding='utf-8')
 plan=json.loads((OUT/'production-plan.json').read_text(encoding='utf-8'));byid={r['id']:r for r in plan['types']}
 for r in rows:
  original=byid[r['researchId']];near=original['nearestExisting'];sources='\n'.join('- ['+plan['sources'][s]['title']+']('+plan['sources'][s]['url']+')'for s in r['sourceRefs'])
  design=f"# {r['researchId']} {r['name']}\n\n- 제작단위: {r['assetUnit']} / 게임분류: {r['catalogueCategory']}\n- 식별구성: {r['features']}\n- 모델로 표현한 기능부: {', '.join(r['drawnFunctionalFeatures'])}\n- 원안판정: {r['status']}\n- 실제치수: {r['dimensions']} (게임단위, 미터환산없음)\n- 가까운 보유비교물: {near['name']} / `{near['assetId']}` / `{near['path']}`\n\n{original['difference']}\n\n## 기능 범위\n\n정적 조형물이다. 생산·의료·하역·이동장비 작동은 구현하지 않았다. 단일 독립 모델이며 별도 배치세트를 포함하지 않는다. 건물은 지상 포털에서 기존 공통 단층 공간으로 전환하며 외관의 세부 내부를 재현한 것이 아니다. 실내모듈은 별도 소품으로 배치하며 공통 실내에 자동으로 삽입되지 않는다. 외부계단·플랫폼·승강설비의 실제 높이별 보행은 지원하지 않는다.\n\n## 참고\n\n{sources}\n\n공식 자료의 기능·시설군을 참고한 독창적 단순화 모델이며 특정 시설의 도면·정확한 복원은 아니다.\n"
  (OUT/r['glb']).with_suffix('.DESIGN.md').write_text(design,encoding='utf-8')
 # All actual exported meshes at identical pixels/game-unit and ground baseline.
 scalehtml='<!doctype html><html lang="ko"><meta charset="utf-8"><title>실제 GLB 동일 축척</title><body style="font-family:Malgun Gothic;background:#f0ede4"><h1>430개 실제 GLB · 같은 축척</h1><p>20px = 게임1단위 / 바닥선 통일 / 실제 미터 환산 없음. 개별 미리보기와 달리 모델 크기에 맞춰 확대하지 않았습니다.</p><a href="gallery.html">전체 갤러리</a>'
 for start in range(0,len(rows),24):
  group=rows[start:start+24];im=Image.new('RGB',(2160,4*410),'#f0ede4');draw=ImageDraw.Draw(im)
  for i,r in enumerate(group):
   x=(i%6)*360;y=(i//6)*410;im.paste(Image.open(OUT/'scale'/f"{r['researchId']}.png"),(x,y));draw.text((x+8,y+360),r['researchId']+' '+r['name'],font=font(15),fill='#344b54');draw.text((x+8,y+388),f"W{r['dimensions']['width']:.1f} D{r['dimensions']['depth']:.1f} H{r['dimensions']['height']:.1f}",font=font(14),fill='#617579')
  name=f'scale-{start+1:03}-{start+len(group):03}.jpg';im.save(OUT/name,quality=90);scalehtml+=f'<h2>{start+1}–{start+len(group)}</h2><img style="width:100%;max-width:2160px" src="{name}">'
 (OUT/'scale-index.html').write_text(scalehtml+'</body></html>',encoding='utf-8')
 # Overview sheets are screen-fit for reviewing identifying equipment.
 for start in range(0,len(rows),24):
  group=rows[start:start+24];im=Image.new('RGB',(2160,4*390),'#f0ede4');draw=ImageDraw.Draw(im)
  for i,r in enumerate(group):
   x=i%6*360;y=i//6*390;im.paste(Image.open(OUT/r['preview']).resize((350,350)),(x+5,y));draw.text((x+8,y+350),r['researchId']+' '+r['name'],font=font(15),fill='#344b54')
  im.save(OUT/f'overview-{start+1:03}-{start+len(group):03}.jpg',quality=91)
 mapping=json.loads((OUT/'original-plan-mapping.json').read_text(encoding='utf-8'));completed={r['researchId']:r for r in rows}
 for item in mapping:
  if item['id']in completed:item['productionState']='독립 GLB·개별사양·3뷰 제작';item['actualPath']=completed[item['id']]['gamePath'];item['geometrySHA256']=completed[item['id']]['geometrySHA256']
 (OUT/'original-plan-mapping.json').write_text(json.dumps(mapping,ensure_ascii=False,indent=2),encoding='utf-8')
 (OUT/'README.md').write_text('# 시설 확장 제작\n\n원안551행 중 독립 모델430개. 세트121개는 별도 구성·승인 대기. 모델 수를 독립 건물 수로 합산하지 않는다. 건물250·옥외/부속설비100·실내모듈80개. 실내모듈은 소품 분류이며 공통 실내에 자동 삽입되지 않는다.\n\n+Y위/+Z앞/바닥중앙/원래게임단위/미터환산null. 밝은 불투명PBR정점색, 외부 메시·텍스처·새 패키지 없음. 공장·연구동의 개방 서비스 베이는 장비가 읽히도록 한 조형적 단순화이며 실내를 모두 실제로 드나들 수 있다는 뜻이 아니다. 건물 지상포털만 기존 공통단층공간과 연결한다.\n\n고유유형의 최종 사용자 시각검토 전이다. 실제 생산/치료/하역/장비애니메이션/교량통행/층간이동은 미구현. 운영 배포를 실행하지 않았다.\n',encoding='utf-8')

def main():
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--gallery-only',action='store_true');p.add_argument('--only-new',action='store_true');p.add_argument('--workers',type=int,default=3);args=p.parse_args()
 rows=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))['assets']
 if not args.gallery_only:
  with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers)as pool:
   for i,r in enumerate(pool.map(views,[r for r in rows if not args.only_new or not (OUT/r["preview"]).exists()]),1):
    if i%20==0:print('ACTUAL GLB 3-VIEWS '+str(i)+'/'+str(len(rows)),flush=True)
 publish(rows);print('PUBLISHED '+str(len(rows)),flush=True)
if __name__=='__main__':main()
