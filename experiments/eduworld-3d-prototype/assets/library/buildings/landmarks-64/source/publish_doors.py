"""Refresh current galleries and show every doorway with a real-GLB before/after."""
import json,zipfile,struct,html,math,copy
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
import refine_doors as r
import publish_phase4 as publish
import publish_collection as sheets
OUT=r.OUT;RUN=r.RUN;b=r.b

def read_glb(raw):
    size=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+size]);binary=raw[28+size:];h=r.H()
    def acc(i):
        a=doc['accessors'][i];v=doc['bufferViews'][a['bufferView']];dim={'VEC3':3,'VEC4':4,'SCALAR':1}[a['type']];dtype={5126:'<f4',5123:'<u2',5125:'<u4'}[a['componentType']]
        return np.frombuffer(binary,dtype=dtype,count=a['count']*dim,offset=v.get('byteOffset',0)+a.get('byteOffset',0)).reshape(a['count'],dim)
    for m in doc['meshes']:
        for p in m['primitives']:
            verts=acc(p['attributes']['POSITION']);col=acc(p['attributes']['COLOR_0'])
            for inds in acc(p['indices']).reshape(-1,3):h.mesh.add_tri(p['material'],*(tuple(map(float,verts[i]))for i in inds),tuple(map(float,col[inds[0]])))
    return h

def compare(row,archive):
    entry=row['entryDesign'];now=read_glb((OUT/row['glb']).read_bytes());before=read_glb(archive.read(row['glb']));delta=np.asarray(entry['bodyProof']['sourceToPreviousOffset'])-entry['bodyProof']['sourceToCurrentOffset']
    for mat,ts in before.mesh.tris.items():before.mesh.tris[mat]=[(tuple(np.asarray(a)+delta),tuple(np.asarray(bb)+delta),tuple(np.asarray(c)+delta),n,col)for a,bb,c,n,col in ts]
    old=np.asarray(entry['previousDoorCentre'])+delta;new=np.asarray(entry['doorCentre']);lo=np.minimum(old,new)-[2.1,1,2.2];hi=np.maximum(old,new)+[2.1,2.6,.8];lo[1]=0;hi[1]=4.4
    # Zero-area camera markers are used only by this image rasterizer. Never exported.
    for model in(before,now):
        cut=r.clipped(model,lo,hi)
        for x in(lo[0],hi[0]):
            for y in(lo[1],hi[1]):
                for z in(lo[2],hi[2]):cut.mesh.tris.setdefault(0,[]).append(((x,y,z),(x,y,z),(x,y,z),(0,1,0),b.P['white']))
        b.render(cut,RUN/(row['candidateId']+('-before.png'if model is before else'-after.png')),600,yaw=-.45,pitch=.28)
    image=Image.new('RGB',(1200,695),'#f0ede4');d=ImageDraw.Draw(image);d.text((20,12),row['candidateId']+' · '+row['koreanName'],font=b.font(25),fill='#344b54')
    for i,label in enumerate(('이전','부착·개별 디자인 적용')):
        with Image.open(RUN/(row['candidateId']+('-before.png'if i==0 else'-after.png')))as im:image.paste(im,(i*600,55))
        d.text((i*600+20,657),label,font=b.font(21),fill='#344b54')
    image.save(OUT/row['candidateId']/'entry-before-after.jpg',quality=93)

def main():
    publish.publish();rows=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))['assets'];target=[x for x in rows if x.get('entryDesign')]
    assert len(target)==51
    with zipfile.ZipFile(RUN/'before-landmarks64.zip')as archive:
        for row in target:compare(row,archive)
    # Current previews / dimension sheets for every earlier phase, not only phase 4.
    for phase in(2,3):
        subset=[x for x in rows if x['phase']==phase]
        for i in range(3):sheets.overview(subset[i*8:(i+1)*8],f'phase{phase}-overview-{i+1:02d}.jpg',f'랜드마크{phase}차 · 출입구보강');sheets.scale_sheet(subset[i*8:(i+1)*8],f'phase{phase}-scale-{i+1:02d}.png')
    for k in range(7):
        subset=target[k*8:(k+1)*8];im=Image.new('RGB',(1800,70+470*math.ceil(len(subset)/4)),'#f0ede4');d=ImageDraw.Draw(im);d.text((20,16),f'랜드마크 개별 입구 · {k+1}/7',font=b.font(28),fill='#344b54')
        for j,row in enumerate(subset):
            x=j%4*450;y=70+j//4*470
            with Image.open(OUT/row['candidateId']/'entry-closeup.png')as pic:pic.thumbnail((440,385));im.paste(pic,(x+(450-pic.width)//2,y))
            d.text((x+12,y+390),row['koreanName'],font=b.font(21),fill='#344b54');d.text((x+12,y+425),row['candidateId']+' · '+row['entryDesign']['canopy'],font=b.font(16),fill='#617579')
        im.save(OUT/f'door-overview-{k+1:02d}.jpg',quality=93)
    css='body{font:16px system-ui,sans-serif;background:#f0ede4;color:#344b54;margin:24px}a{color:#176b7b}header{max-width:1400px;margin:auto}main{max-width:1500px;margin:auto;display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:18px}article{background:#fff;border-radius:12px;overflow:hidden;padding:12px}article img{width:100%}h2{font-size:21px}p{line-height:1.7}input{padding:10px;width:min(90%,700px);margin:15px 0}[hidden]{display:none!important}'
    page='<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>랜드마크 개별 출입구52개</title><style>'+css+'</style><header><h1>랜드마크 개별 출입구 · 52개</h1><p>51개 공통 임시문을 각 건물의 형태와 재료에 맞게 바꾸고 실제 본체에 부착했습니다. 이미 연결된 루브르 유리 전실은 유지했습니다. 개구형12개는 기존 외관과 보행을 보존했습니다.</p><p><a href="gallery.html">전체64개3D갤러리</a> · <a href="phase2-entry-preview.html">1·2차31개 출입·경회루</a> · <a href="phase3-entry-preview.html">3차23개</a> · <a href="phase4-entry-preview.html">4차10개</a> · <a href="entry-designs.csv">전체 개별설계표</a></p><p>게임용 양식 해석이며 실제 역사적 출입구를 실측 복원한 것은 아닙니다. 전후 비교는 같은 본체 좌표·카메라 창을 사용합니다. 확대 사진은 주변 본체를 잘라 문과의 접합을 보여줍니다. 공통 단층 실내 연결은 유지합니다.</p><input id="q" placeholder="이름·후보ID·문 디자인 검색"><span id="count"></span></header><main>'
    import csv
    with(OUT/'entry-designs.csv').open('w',encoding='utf-8-sig',newline='')as f:
        writer=csv.writer(f);writer.writerow(['후보ID','건물','설계','문틀','문재료','캐노피','문X','문Z','실내','상태'])
        for row in rows:
            if row['interiorType']=='none':continue
            e=row.get('entryDesign');desc=e['description']if e else'기존 피라미드 개구부에 연결된 유리 전실·양개문 유지';name=row['koreanName'];cid=row['candidateId'];group=cid.split('-')[0].lower();image=cid+'/entry-before-after.jpg'if e else row['preview'];search=html.escape(cid+' '+name+' '+desc)
            writer.writerow([cid,name,desc,e['surround']if e else'silver',e['leafMaterial']if e else'blueframe',e['canopy']if e else'glazed vestibule',row['entrance']['x'],row['entrance']['z'],row['interiorType'],'새개별디자인'if e else'기존연결전실유지'])
            page+=f'<article data-search="{search}"><img loading="lazy" src="{image}" alt="{html.escape(name)} 출입구 전후 비교"><h2>{cid} · {html.escape(name)}</h2><p>{html.escape(desc)}</p><p><a href="{group}-gallery.html?model={row["assetId"]}">건물 전체3D</a>'+(f' · <a href="{cid}/entry-closeup.png">입구 확대</a>'if e else'')+f' · <a href="{cid}/DESIGN.md">설계</a></p></article>'
    page+='</main><script>const q=document.querySelector("#q");function filter(){let n=0;document.querySelectorAll("article").forEach(a=>{a.hidden=!a.dataset.search.toLowerCase().includes(q.value.toLowerCase());if(!a.hidden)n++});document.querySelector("#count").textContent=n+"개"}q.oninput=filter;filter()</script></html>'
    (OUT/'door-review.html').write_text(page,encoding='utf-8')
    for name in('gallery.html','sky-gallery.html','twr-gallery.html','cul-gallery.html','her-gallery.html','inf-gallery.html'):
        f=OUT/name;s=f.read_text(encoding='utf-8');s=s.replace('<header>','<header><p><a href="door-review.html">개별 출입구52개 · 확대·전후비교</a></p>',1);f.write_text(s,encoding='utf-8')
    print('Published 51 attached-door comparisons / 52-row design table / current 64 GLBs',flush=True)

if __name__=='__main__':main()
