"""Compare the immediately preceding faces to the new per-animal style."""
import html,io,itertools,json,math,os,zipfile
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
import build_refinement as b
from apply_animal_faces import RUN,REV,SAMPLES,PLAN
from world_common import font

class MemoryGLB:
    def __init__(self,data):self.data=data
    def read_bytes(self):return self.data

def face_crop(mesh,row,source,target,fallback=None):
    points=b.vertices(mesh);eyes=[np.asarray(a['position']) for a in row['anchors'].values() if a.get('kind')=='eye-reference']
    if not eyes and fallback:
        old=row['dimensionsGameUnits'];new=fallback['dimensionsGameUnits'];ratio=np.array([old[k]/new[k] for k in ('width','height','depth')])
        eyes=[np.asarray(a['position'])*ratio for a in fallback['anchors'].values() if a.get('kind')=='eye-reference']
    with Image.open(source) as im:
        if not eyes:im.resize((400,400),Image.Resampling.LANCZOS).save(target);return
        e=np.asarray(eyes);span=max(float(np.ptp(e,axis=0).max()),.001)
        centre=e.mean(0)+np.array([0,-span*.20,span*.10]);radius=span*1.25
        a,c=math.radians(-35),math.radians(18 if row.get('number',0)<129 else 27)
        right=np.array([math.cos(a),0,math.sin(a)]);up=np.array([math.sin(a)*math.sin(c),math.cos(c),-math.cos(a)*math.sin(c)])
        rotation=np.array([right,up,np.cross(right,up)]);proj=points@rotation.T;lo,hi=proj.min(0),proj.max(0);mid=(lo+hi)/2;scale=640*.82/max(hi[0]-lo[0],hi[1]-lo[1])
        q=centre@rotation.T;cx=(q[0]-mid[0])*scale+320;cy=-(q[1]-mid[1])*scale+640*.49
        rad=max(36,min(250,radius*scale));left=max(0,int(cx-rad));top=max(0,int(cy-rad));right=min(640,int(cx+rad));bottom=min(640,int(cy+rad))
        im.crop((left,top,right,bottom)).resize((400,400),Image.Resampling.LANCZOS).save(target)

def main():
    report=json.loads((b.OUT/'face-validation.json').read_text(encoding='utf-8'));assert report['allPassed'] and report['models']==172
    rows=[r for r in json.loads((b.OUT/'manifest.json').read_text(encoding='utf-8'))['assets'] if r['groupKind']=='animals'];assert len(rows)==172
    folder=b.OUT/'face-comparison';folder.mkdir(exist_ok=True)
    with zipfile.ZipFile(RUN/'before-cute-faces.zip') as z:
        for r in rows:
            p=b.ROOT/r['libraryPath'];old=json.loads(z.read(r['libraryPath'].replace('.glb','.asset.json')))
            before=folder/(p.stem+'-before.png');before.write_bytes(z.read(r['libraryPath'].replace('.glb','-preview.png')))
            before_side=folder/(p.stem+'-before-side.png');before_side.write_bytes(z.read(r['libraryPath'].replace('.glb','-side.png')))
            old_face=folder/(p.stem+'-before-face.png');new_face=folder/(p.stem+'-after-face.png')
            oldmesh,_=b.read_mesh(MemoryGLB(z.read(r['libraryPath'])));newmesh,_=b.read_mesh(p)
            face_crop(oldmesh,old,before,old_face,r);face_crop(newmesh,r,b.OUT/r['preview'],new_face)
            r.update({'beforeFull':before.relative_to(b.OUT).as_posix(),'beforeFace':old_face.relative_to(b.OUT).as_posix(),'afterFace':new_face.relative_to(b.OUT).as_posix(),
                'beforeSide':before_side.relative_to(b.OUT).as_posix(),'faceScope':'윤곽·표면' if r['anatomy']['faceEyeCountRepresented']==0 else '눈·얼굴',
                'eyeCount':r['anatomy']['faceEyeCountRepresented']})
    chosen=[r for r in rows if r['assetId'].startswith('ew3d-a160-') and r['number'] in SAMPLES]
    sheet=Image.new('RGB',(1800,860),'#f2efe7');d=ImageDraw.Draw(sheet)
    d.text((18,14),'동물 얼굴 데포르메 · 직전 → 적용 후 · 얼굴 부분 확대',font=font(27),fill='#344b63')
    for i,r in enumerate(chosen):
        x=i%5*360;y=65+i//5*395
        for k,key in enumerate(('beforeFace','afterFace')):
            with Image.open(b.OUT/r[key]) as im:im.thumbnail((177,280));sheet.paste(im,(x+k*180+(180-im.width)//2,y))
        d.text((x+35,y+285),'직전',font=font(17),fill='#61757a');d.text((x+210,y+285),'적용 후',font=font(17),fill='#344b63')
        d.text((x+10,y+321),r['koreanName']+' · '+r['faceScope'],font=font(19),fill='#344b63')
    sheet.save(b.OUT/'face-before-after.jpg',quality=95)
    page='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>동물 172개 얼굴 데포르메 적용</title><style>body{font:15px Malgun Gothic,system-ui;margin:0;background:#f2efe7;color:#344b63}header{padding:24px 4vw;background:#fffaf1}h1{font-size:26px}p{line-height:1.7}input,select,button{padding:10px;margin:4px;border:1px solid #b6c9c3;border-radius:8px;background:white}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(440px,1fr));gap:20px;padding:22px 4vw}article{padding:18px;background:white;border-radius:12px}.pair{display:grid;grid-template-columns:1fr 1fr}figure{margin:0;text-align:center}img{width:100%;display:block}small{color:#61757a}a{color:#277782}</style><header><h1>동물 172개 · 얼굴과 윤곽 데포르메 적용 완료</h1><p>160유형과 기존 12개 모두 같은 경로·선택 ID로 갱신했습니다.<br>종별 눈 위치·귀·주둥이·부리·겹눈을 살리고, 작은 반사점과 둥근 윤곽으로 친근함을 더했습니다. 몸과 다리 자세는 검증으로 확인했습니다.<br>눈을 새로 표현하지 않는 항목은 기존 구조에 따라 윤곽·표면만 다듬었습니다. 그림은 화면 맞춤이며 얼굴 확대는 실제 모델 미리보기의 부분 확대입니다.</p><p><a href="face-before-after.jpg">대표 10개 얼굴 비교</a> · <a href="face-samples.jpg">대표 10개 전체 모습</a> · <a href="face-validation.json">얼굴·자세 검사</a> · <a href="game-validation.json">448개 게임 로더·배치 검사</a> · <a href="../../../animals/research/face-deformation-plan-2026-10-27/index.html">동물별 적용 기준</a> · <a href="gallery.html">전체 갤러리</a></p><input id="q" placeholder="동물 이름·기준·에셋 ID 검색"><select id="group"><option value="all">전체 분류</option>__GROUPS__</select><select id="view"><option value="face">얼굴 확대</option><option value="full">전체 모습</option><option value="side">측면</option></select><strong id="count"></strong><p><button id="prev">이전</button><span id="page"></span><button id="next">다음</button></p></header><main id="grid"></main><script>const rows=__DATA__;let page=0;const $=s=>document.querySelector(s),esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));function show(){const q=$('#q').value.toLowerCase(),g=$('#group').value,v=$('#view').value,a=rows.filter(r=>(g==='all'||g===r.group)&&[r.koreanName,r.variantName,r.assetId,r.faceDesignPlan.face,r.faceDesignPlan.identity].join(' ').toLowerCase().includes(q));page=Math.min(page,Math.max(0,Math.ceil(a.length/24)-1));$('#count').textContent=a.length+'개';$('#page').textContent=(page+1)+' / '+Math.max(1,Math.ceil(a.length/24));$('#prev').disabled=!page;$('#next').disabled=(page+1)*24>=a.length;const pair=v==='face'?['beforeFace','afterFace']:v==='side'?['beforeSide','sidePreview']:['beforeFull','preview'];$('#grid').innerHTML=a.slice(page*24,page*24+24).map(r=>`<article><h2>${esc(r.koreanName)} · ${esc(r.variantName)}</h2><small>${esc(r.faceScope)} · ${esc(r.group)}</small><div class="pair">${pair.map((k,i)=>`<figure><img loading="lazy" src="${r[k]}" alt="${esc(r.koreanName)} ${i?'적용 후':'직전'}"><figcaption>${i?'적용 후':'직전'}</figcaption></figure>`).join('')}</div><p>${esc(r.faceDesignPlan.face)}<br>${esc(r.faceDesignPlan.identity)}</p><small>${esc(r.faceDesignPlan.caution)}</small><p><a href="${r.glb}">현재 GLB</a> · <a href="${r.glb.replace('.glb','.asset.json')}">사양</a></p></article>`).join('')}$('#q').oninput=$('#group').onchange=()=>{page=0;show()};$('#view').onchange=show;$('#prev').onclick=()=>{page--;show()};$('#next').onclick=()=>{page++;show()};show();</script></html>'''
    groups=list(dict.fromkeys(r['group'] for r in rows));page=page.replace('__GROUPS__',''.join('<option>'+html.escape(g)+'</option>' for g in groups)).replace('__DATA__',json.dumps(rows,ensure_ascii=False,separators=(',',':')))
    # From characters/realism-refinement the animals collection is two levels up.
    page=page.replace('../../../animals/','../../animals/')
    (b.OUT/'face-gallery.html').write_text(page,encoding='utf-8')
    (b.OUT/'face-manifest.json').write_text(json.dumps({'revision':REV,'assetCount':172,'assets':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    rootpage=b.OUT/'gallery.html';text=rootpage.read_text(encoding='utf-8')
    if 'cute-faces-r4' not in text:rootpage.write_text(text.replace('</header>','<p id="cute-faces-r4"><a href="face-gallery.html">動物 얼굴·윤곽 172개 적용 · 직전/적용 후 비교</a></p></header>'.replace('動物','동물'),1),encoding='utf-8')
    app={'status':'applied','revision':REV,'models':172,'types':160,'legacyModels':12,'comparison':'../../../../characters/realism-refinement/face-gallery.html'}
    plan_folder=PLAN.parent;app['comparison']=Path(os.path.relpath(b.OUT/'face-gallery.html',plan_folder)).as_posix()
    (plan_folder/'application-status.json').write_text(json.dumps(app,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'published':172,'comparison':str(b.OUT/'face-gallery.html')},ensure_ascii=False))
if __name__=='__main__':main()
