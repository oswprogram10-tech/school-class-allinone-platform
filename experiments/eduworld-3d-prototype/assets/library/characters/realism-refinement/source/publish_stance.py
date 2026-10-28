"""Readable immediate-before/after review and scoped correction report."""
import html,json,math,zipfile
from collections import Counter
from pathlib import Path
from PIL import Image,ImageDraw
import build_refinement as b
from fix_animal_stance import RUN,REV
from world_common import font

LABELS={'ungulate-standing':'발굽동물 · 곧은 서 있는 자세','columnar-standing':'대형 포유류 · 기둥형 지지',
        'digitigrade-standing':'개·고양이류 · 완만한 관절선','folded-hind-rest':'토끼·다람쥐류 · 접힌 뒷다리',
        'compact-rest':'소형 포유류 · 낮은 휴식 자세','low-standing':'길고 낮은 몸 · 짧은 지지 다리',
        'plantigrade-standing':'발바닥 지지 · 완만한 서 있는 자세'}

def main():
    allrows=json.loads((b.OUT/'manifest.json').read_text(encoding='utf-8'))['assets']
    rows=[r for r in allrows if r.get('anatomy',{}).get('legPostureRevision')==REV];assert len(rows)==57
    before=b.OUT/'stance-before';before.mkdir(exist_ok=True)
    with zipfile.ZipFile(RUN/'before-stance-correction.zip') as z:
        for r in rows:
            key=r['libraryPath'].replace('.glb','-side.png');target=before/Path(key).name;target.write_bytes(z.read(key))
            r['stanceBefore']=target.relative_to(b.OUT).as_posix();r['stanceLabel']=LABELS[r['anatomy']['legPosture']]
    selection=[next(r for r in rows if r['assetId'].startswith('ew3d-a160-') and r['number']==n) for n in (5,3,25,9,10,11)]
    sheet=Image.new('RGB',(1800,880),'#f2efe7');draw=ImageDraw.Draw(sheet)
    draw.text((22,14),'다리 자세 수정 · 직전 → 수정 후 · 자동 화면 맞춤',font=font(28),fill='#344b63')
    for i,r in enumerate(selection):
        x=i%3*600;y=65+i//3*405
        for k,key in enumerate(('stanceBefore','sidePreview')):
            with Image.open(b.OUT/r[key]) as im:im.thumbnail((295,300));sheet.paste(im,(x+k*300+(300-im.width)//2,y))
        draw.text((x+80,y+300),'직전',font=font(19),fill='#61757a');draw.text((x+375,y+300),'수정 후',font=font(19),fill='#344b63')
        draw.text((x+15,y+335),r['koreanName']+' · '+r['stanceLabel'],font=font(19),fill='#344b63')
    sheet.save(b.OUT/'stance-before-after.jpg',quality=95)
    page='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>동물 57개 다리 자세 수정</title><style>body{margin:0;background:#f2efe7;color:#344b63;font:16px Malgun Gothic,system-ui}header{padding:24px 4vw;background:#fffaf1}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(480px,1fr));gap:20px;padding:24px 4vw}article{background:white;padding:18px;border-radius:12px}.pair{display:grid;grid-template-columns:1fr 1fr}figure{margin:0;text-align:center}img{width:100%}p{line-height:1.7}input{padding:12px;border:1px solid #bdcbc5;border-radius:8px}a{color:#277782}</style><header><h1>동물 57개 · 종류별 다리 자세 수정</h1><p>말·소·사슴 등은 거의 곧은 지지축, 개·고양이는 완만한 관절선, 토끼·다람쥐는 몸 아래에 접힌 뒷다리로 구분했습니다.<br>다리 관절이 없는 막대로 만드는 대신, 서 있을 때 드러나는 굴곡의 크기와 발 위치를 조정했습니다. 수치는 게임 제작용이며 해부학적 계측치가 아닙니다.<br>인물·조류·양서류·수중 생물·곤충 등 다른 모델 391개는 직전 파일 그대로입니다. 그림은 화면 맞춤으로 확대되므로 실제 크기 비교용이 아닙니다.</p><p><a href="stance-before-after.jpg">대표 6개 직전/수정 후 측면</a> · <a href="stance-validation.json">57개 지지축·접지 검사</a> · <a href="gallery.html">전체 448개 갤러리</a></p><input id="q" placeholder="동물·자세 검색"><span id="count"></span></header><main id="grid"></main><script>const rows=__DATA__,esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));function show(){const q=document.querySelector('#q').value.toLowerCase(),a=rows.filter(r=>(r.koreanName+' '+r.variantName+' '+r.stanceLabel).toLowerCase().includes(q));document.querySelector('#count').textContent=a.length+'개';document.querySelector('#grid').innerHTML=a.map(r=>`<article><h2>${esc(r.koreanName)} · ${esc(r.variantName)}</h2><p>${esc(r.stanceLabel)}</p><div class="pair"><figure><img loading="lazy" src="${r.stanceBefore}" alt="${esc(r.koreanName)} 직전 자세"><figcaption>직전</figcaption></figure><figure><img loading="lazy" src="${r.sidePreview}" alt="${esc(r.koreanName)} 수정 후 자세"><figcaption>수정 후</figcaption></figure></div><p><a href="${r.glb}">현재 GLB</a> · <a href="${r.preview}">현재 정면</a></p></article>`).join('')}document.querySelector('#q').oninput=show;show();</script></html>'''
    (b.OUT/'stance-gallery.html').write_text(page.replace('__DATA__',json.dumps(rows,ensure_ascii=False,separators=(',',':'))),encoding='utf-8')
    mainpage=b.OUT/'gallery.html';text=mainpage.read_text(encoding='utf-8')
    link='<p id="animal-stance-r3"><a href="stance-gallery.html">동물 다리 자세 수정 57개 · 직전/수정 후 측면 비교</a> · <a href="game-render-overview.jpg">현재 게임 3D 표시 표본</a></p>'
    if 'animal-stance-r3' not in text:mainpage.write_text(text.replace('</header>',link+'</header>',1),encoding='utf-8')
    summary={'revision':REV,'modifiedModels':57,'preservedModels':391,'postureCounts':dict(Counter(r['anatomy']['legPosture'] for r in rows)),
        'all448ParserAndPlacementPassed':json.loads((b.OUT/'game-validation.json').read_text())['allPassed'],
        'unchangedAssetIDs':True,'affectedGLBBytes':sum(r['bytes'] for r in rows),'sourceReferences':[
        'https://pressbooks.umn.edu/largeanimalanatomy/chapter/pelvic-limb/',
        'https://ncstate.pressbooks.pub/unit2musculoskeletal/chapter/lab-6-ungulate-tl-highlights/',
        'https://pmc.ncbi.nlm.nih.gov/articles/PMC7606876/',
        'https://zootaiping.gov.my/en/animal/157/details']}
    (RUN/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
