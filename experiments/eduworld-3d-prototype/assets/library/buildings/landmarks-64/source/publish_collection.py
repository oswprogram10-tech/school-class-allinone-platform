"""Publish the combined 31-model library while keeping the original eight GLBs."""
import json,base64,math,sys,html,struct
import numpy as np
from PIL import Image,ImageDraw
import build_phase2 as p
b=p.b;OUT=p.OUT

def overview(rows,name,title):
    im=Image.new('RGB',(1800,70+math.ceil(len(rows)/4)*470),'#f0ede4');d=ImageDraw.Draw(im);d.text((22,18),title,font=b.font(28),fill='#344b54')
    for i,r in enumerate(rows):
        x=i%4*450;y=70+i//4*470
        with Image.open(OUT/r['preview'])as pic:pic.thumbnail((440,385));im.paste(pic,(x+(450-pic.width)//2,y))
        d.text((x+12,y+388),r['koreanName'],font=b.font(21),fill='#344b54');d.text((x+12,y+425),r['candidateId']+f" · H {r['dimensionsGameUnits']['height']:.2f} · {r['triangles']:,}면",font=b.font(15),fill='#617579')
    im.save(OUT/name,quality=94)

def read_model(row):
    raw=(OUT/row['glb']).read_bytes();size=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+size]);binary=raw[28+size:]
    identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
    assert all(node.get('translation',[0,0,0])==[0,0,0]and node.get('rotation',[0,0,0,1])==[0,0,0,1]and node.get('scale',[1,1,1])==[1,1,1]and node.get('matrix',identity)==identity for node in doc['nodes']),'Scale reader expects the current identity-node exporter'
    def accessor(index):
        a=doc['accessors'][index];view=doc['bufferViews'][a['bufferView']];dim={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']];dtype={5126:'<f4',5123:'<u2',5125:'<u4'}[a['componentType']]
        assert 'byteStride'not in view
        return np.frombuffer(binary,dtype=dtype,count=a['count']*dim,offset=view.get('byteOffset',0)+a.get('byteOffset',0)).reshape(a['count'],dim)
    model=b.House()
    for mesh in doc['meshes']:
        for primitive in mesh['primitives']:
            positions=accessor(primitive['attributes']['POSITION']);colors=accessor(primitive['attributes']['COLOR_0']);indices=accessor(primitive['indices']).reshape(-1,3)
            for tri in indices:model.mesh.add_tri(primitive['material'],*(tuple(map(float,positions[i]))for i in tri),tuple(map(float,colors[tri[0]])))
    return model

def scale_sheet(rows,name):
    h=b.House();x=0;centres=[]
    for r in rows:
        model=read_model(r)
        w=r['dimensionsGameUnits']['width'];x+=w/2+1.6;centres.append(x)
        for mat,ts in model.mesh.tris.items():h.mesh.tris.setdefault(mat,[]).extend([(tuple(np.asarray(a)+(x,0,0)),tuple(np.asarray(bb)+(x,0,0)),tuple(np.asarray(c)+(x,0,0)),normal,col)for a,bb,c,normal,col in ts])
        x+=w/2+1.6
    h.box(-8,0,0,5,3.5,4,'cream');h.box(-8,3.5,0,5.4,.18,4.4,'roof',1)
    h.box(-15,.78,0,.42,.7,.28,'blue');h.cylinder(-15,1.48,0,.18,.32,'cream',12)
    for sx in (-.12,.12):h.box(-15+sx,0,0,.13,.8,.16,'wood')
    b.render(h,OUT/name,2200,yaw=0,pitch=0)
    points=np.asarray([a for ts in h.mesh.tris.values()for t in ts for a in t[:3]]);lo=points.min(0);hi=points.max(0);scale=min(2200*.82/(hi[0]-lo[0]),2200*.78/(hi[1]-lo[1]));baseline=2200*.51+(hi[1]+lo[1])/2*scale
    with Image.open(OUT/name)as img:
        yy=np.where(np.any(np.asarray(img)!=[240,237,228],axis=2))[0];top=max(0,int(yy.min())-55)
        img=img.crop((0,top,2200,min(2200,int(baseline)+140)));d=ImageDraw.Draw(img);d.text((22,12),'동일 게임 축척 · 성인 1.8 / 점포 3.68 · 실제 미터 축척과 구분',font=b.font(24),fill='#344b54')
        d.line((60,baseline+8-top,2140,baseline+8-top),fill='#b5c0b6',width=2)
        labels=[(-15,'성인','1.80',''),(-8,'점포','3.68','')]+[(xx,r['koreanName'],f"{r['dimensionsGameUnits']['height']:.2f}",r['candidateId'])for xx,r in zip(centres,rows)]
        for xx,label,height,cid in labels:
            px=(xx-(lo[0]+hi[0])/2)*scale+1100
            for k,line in enumerate([cid,label[:6],label[6:],height]):d.text((px,baseline+17-top+k*24),line,font=b.font(16),anchor='mt',fill='#344b54')
        img.save(OUT/name)

def card(r,modal=False):
    esc=html.escape;dim=r['dimensionsGameUnits'];group=r['candidateId'].split('-')[0].lower();phase=r.get('phase',1)
    view=f'<button data-view="{r["assetId"]}">3D 보기</button>'if modal else f'<a class="view" href="{group}-gallery.html?model={r["assetId"]}">3D 보기</a>'
    status='계단으로 마루 출입 가능'if r.get('walkSurface')else'공통 실내 연결'if r['interiorType']!='none'else'외관 전시형 · 별도 실내 없음'
    return f'<article data-name="{esc(r["koreanName"]+" "+r["englishName"]+" "+r["candidateId"])}" data-group="{group}" data-phase="{phase}"><img src="{r["preview"]}" alt="{esc(r["koreanName"])}"><section><small>{r["candidateId"]} · {"2차 신규"if phase==2 else"1차·입구 보강"}</small><h2>{esc(r["koreanName"])}</h2><p>{esc(r["designFeatures"][0])}</p><small>W {dim["width"]:.2f} × D {dim["depth"]:.2f} × H {dim["height"]:.2f} · {r["triangles"]:,}면</small><p>{status}</p>{view}<p><a href="{r["sidePreview"]}">측면</a> · <a href="{r["rearPreview"]}">뒤·위</a> · <a href="{r["glb"]}" download>GLB</a> · <a href="{r["candidateId"]}/DESIGN.md">제작 범위</a></p></section></article>'

def publish():
    old=[]
    for cid in b.IDS:
        r=json.loads((OUT/cid/('ew3d-landmark-'+cid.lower()+'-v1.asset.json')).read_text(encoding='utf-8'));r={**r,'phase':1};old.append(r)
    new=json.loads((OUT/'phase2-manifest.json').read_text(encoding='utf-8'))['assets'];rows=old+new
    assert len(rows)==31 and len(new)==23 and len({r['assetId']for r in rows})==31
    (OUT/'manifest.json').write_text(json.dumps({'title':'랜드마크31개 · 1차8+2차23','count':31,'plannedCandidates':64,'completedPhaseCounts':{'1':8,'2':23},'remainingCandidates':33,'assets':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    sys.path.insert(0,str(OUT.parent/'commercial-culture-transport-650x2/source'));from build_collection import STYLE,VIEWER
    header='<header><h1>랜드마크 · 31개</h1><p>1차 8개와 2차 신규 23개. 밝은 저폴리곤 외관과 게임 등록을 완료했습니다.</p><p><a href="phase2-entry-preview.html">31개 게임 체험</a> · <a href="entry-preview.html">기존 8개 체험</a> · <a href="review-phase2.html">새23개 모아보기·축척</a> · <a href="entrance-before-after.jpg">루브르·경회루 입구 보강</a> · <a href="README.md">제작·기능 범위</a></p><p>경회루 계단·마루 보행은 유지합니다. 다른 새 건물은 외관과 공통 단층 실내를 제공하며 전망대·교량·계단·상층 보행은 별도 기능입니다. 개별 사진은 화면 맞춤 크기입니다.</p><nav><input id="q" aria-label="검색" placeholder="이름·영문·후보 ID 검색"><select id="phase" aria-label="제작 단계"><option value="">전체 단계</option><option value="2">2차 신규23개</option><option value="1">1차8개</option></select><select id="group" aria-label="분류"><option value="">전체 분류</option><option value="sky">마천루</option><option value="twr">전망탑</option><option value="cul">문화 건축</option><option value="her">역사 건축</option></select><span id="count">31개</span></nav></header>'
    start=f'<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>랜드마크31개</title><style>{STYLE}[hidden]{{display:none!important}}</style>'
    controls='''<script>const $=s=>document.querySelector(s);function filter(){let n=0;document.querySelectorAll('article').forEach(a=>{a.hidden=!a.dataset.name.toLowerCase().includes($('#q').value.toLowerCase())||($('#phase').value&&a.dataset.phase!==$('#phase').value)||($('#group').value&&a.dataset.group!==$('#group').value);if(!a.hidden)n++});$('#count').textContent=n+'개'}$('#q').oninput=$('#phase').onchange=$('#group').onchange=filter;filter();</script>'''
    (OUT/'gallery.html').write_text(start+header+'<main>'+''.join(card(r)for r in rows)+'</main>'+controls+'</html>',encoding='utf-8')
    for group in ('sky','twr','cul','her'):
        subset=[r for r in rows if r['candidateId'].lower().startswith(group+'-')]
        embedded=[{'assetId':r['assetId'],'name':r['koreanName'],'variant':'2차'if r['phase']==2 else'1차·보강','embedded':base64.b64encode((OUT/r['glb']).read_bytes()).decode()}for r in subset]
        viewer=VIEWER.replace('../../../../../','../../../../').replace('MODELS',json.dumps(embedded,ensure_ascii=False))
        page=start+'<header><h1>랜드마크 3D 보기</h1><p><a href="gallery.html">전체31개로 돌아가기</a> · 드래그로 회전 · 휠로 확대</p></header><main>'+''.join(card(r,True)for r in subset)+'</main><dialog id="viewer"><div class="viewerbar"><strong id="title"></strong><button id="close">닫기</button></div><p id="hint"></p><canvas id="canvas"></canvas></dialog>'+viewer+'</html>'
        (OUT/(group+'-gallery.html')).write_text(page,encoding='utf-8')
    review=start+'<header><h1>2차 신규23개 · 모아보기·동일 축척</h1><a href="gallery.html">전체31개 보기</a><p>개별 사진 모아보기와 동일 축척판을 구분했습니다. 계단 보행을 새23개에 일괄 적용하지 않았습니다.</p></header><main style="display:block">'
    for i in range(3):
        subset=new[i*8:(i+1)*8];image=f'phase2-overview-{i+1:02d}.jpg';scale=f'phase2-scale-{i+1:02d}.png'
        overview(subset,image,f'랜드마크 2차 · {i+1}/3 · '+str(len(subset))+'개');scale_sheet(subset,scale)
        review+=f'<h2>{i+1}/3 · 개별 화면 맞춤</h2><img style="width:100%" src="{image}"><h2>같은 축척</h2><img style="width:100%" src="{scale}">'
    (OUT/'review-phase2.html').write_text(review+'</main></html>',encoding='utf-8')
    overview(rows,'overview.jpg','랜드마크31개 · 1차8+2차23')
    print('Published 31 models / 4 local 3D galleries / 3 overview+scale sheets',flush=True)

if __name__=='__main__':publish()
