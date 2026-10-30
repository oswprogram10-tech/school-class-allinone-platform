from pathlib import Path
import json,sys,collections,math
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'experiments/eduworld-3d-prototype/assets/library/buildings/facility-expansion-20261027';GAME=OUT.parents[3];RUN=ROOT/'.mece/runs/EW-FACILITY-PRODUCTION-20261027'
sys.path.insert(0,str(OUT/'source'));from publish_facilities import read_model,render,font
plan=json.loads((OUT/'production-plan.json').read_text(encoding='utf-8'));unique={r['nearestExisting']['path']:r['nearestExisting']for r in plan['types']}
checks=[];folder=RUN/'existing-visual-comparison';folder.mkdir(exist_ok=True)
for i,(p,near)in enumerate(unique.items()):
 try:
  h=read_model(GAME/p);file=folder/f'prior-{i:02}.png';render(h,file,360,yaw=-.62,pitch=.55);checks.append(dict(index=i,path=p,name=near['name'],id=near['assetId'],image=file.name,rendered=True))
 except Exception as e:checks.append(dict(index=i,path=p,name=near['name'],id=near['assetId'],error=str(e),rendered=False))
for start in range(0,len(checks),16):
 group=checks[start:start+16];im=Image.new('RGB',(1440,4*410),'#f0ede4');draw=ImageDraw.Draw(im)
 for i,r in enumerate(group):
  x=i%4*360;y=i//4*410
  if r['rendered']:im.paste(Image.open(folder/r['image']),(x,y))
  draw.text((x+8,y+360),r['name'][:24],font=font(16),fill='#344b54');draw.text((x+8,y+387),r['id'][:35],font=font(12),fill='#617579')
 im.save(folder/f'comparison-{start+1:02}.jpg',quality=91)
(folder/'index.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
# Concrete bounded placement-set plans; no set GLB is made before separate approval.
sets=[]
for r in plan['types']:
 if r['assetUnit']!='한정 부지 세트':continue
 field=r['fieldSlug'];foot={'industry':[18,14],'marine':[22,16],'science':[18,12],'healthcare':[14,12]}[field];parts=[]
 for i,form in enumerate(r['visualProposal'].split('·')):
  tall=any(t in form for t in ['탑','크레인','고로','사일로','터빈','안테나','타워']);long=any(t in form for t in ['벨트','수로','부두','레일','갤러리','램프','선적','배관'])
  w,dep,height=(3,3,8)if tall else (8,2,2)if long else (6,4,3)
  parts.append({'component':form,'quantity':1,'maximumDimensionsGameUnits':{'width':w,'depth':dep,'height':height},'proposedCenter':{'x':[-4,4,0][i%3],'z':[-3,-3,4][i%3]},'staticOnly':True})
 record={'researchId':r['id'],'name':r['name'],'field':r['field'],'status':'awaiting separate placement-set scope approval','maximumFootprintGameUnits':{'width':foot[0],'depth':foot[1]},'components':parts,'objectsAreCountedAs':'one placement set, not independent building count','excludes':['surrounding city/landscape','operating vehicles/ships','animated machinery','functional cargo/medical/production simulation','automatic road/bridge connection']};sets.append(record)
(OUT/'set-scope-approval.json').write_text(json.dumps({'count':121,'unitSystem':'raw EduWorld game units; metersPerGameUnit=null','sets':sets},ensure_ascii=False,indent=2),encoding='utf-8')
text='# 배치 세트121개 · 별도 승인용 고정 범위\n\n아래121개는 아직 모델을 만들지 않았다. 원안 행을 분해한 최소 구성과 최대 대지 범위이다. 모든 치수는 게임 단위이며 실제 미터가 아니다. 각 구성품 수량1, 움직이는 차량·선박·장비·작동 시뮬레이션·주변 조경은 제외한다. 승인된 세트도 독립 건물 수로 세지 않는다. 떨어진 건물을 한 바닥판에 합쳐 독립 건물로 우회하지 않는다.\n\n|ID·유형|최대 대지 W×D|최소 고정 구성(각1개, 최대 W×D×H)|판단|\n|---|---|---|---|\n'
for s in sets:
 f=s['maximumFootprintGameUnits'];parts=' / '.join(p['component']+': '+str(p['maximumDimensionsGameUnits']['width'])+'×'+str(p['maximumDimensionsGameUnits']['depth'])+'×'+str(p['maximumDimensionsGameUnits']['height'])for p in s['components']);text+=f"|{s['researchId']} {s['name']}|{f['width']}×{f['depth']}|{parts}|별도 범위 승인 대기|\n"
(OUT/'set-scope-approval.md').write_text(text,encoding='utf-8')
print(json.dumps({'existingComparisons':len(checks),'renderSuccess':sum(r['rendered']for r in checks),'setPlans':len(sets)},ensure_ascii=True))
