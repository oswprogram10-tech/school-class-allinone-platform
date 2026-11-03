"""Full readback checks and before/after/front/side review of all 448 assets."""
import csv,hashlib,html,json,math,re,sys,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from world_common import validate_glb,font
from plant_geometry import read_mesh,geometry_hash
from collection_io import digest

def write(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def sheets(folder,rows,root,title,prefix='overview',sides=False):
    result=[]
    for start in range(0,len(rows),12):
        selected=rows[start:start+12];canvas=Image.new('RGB',(1600,80+math.ceil(len(selected)/4)*345),'#f2efe7');d=ImageDraw.Draw(canvas)
        d.text((20,18),f'{title} · {start+1}–{start+len(selected)}',font=font(24),fill='#344b63')
        for i,r in enumerate(selected):
            x=i%4*400;y=80+i//4*345
            keys=['preview','sidePreview'] if sides else ['preview']
            for k,key in enumerate(keys):
                with Image.open(root/r[key]) as im:
                    im.thumbnail((196,255) if sides else (390,265));canvas.paste(im,(x+k*200+(200-im.width)//2 if sides else x+(400-im.width)//2,y))
            d.text((x+8,y+260),r['koreanName'][:22],font=font(17),fill='#344b63')
            d.text((x+8,y+288),r.get('variantName','')[:24],font=font(14),fill='#61757a')
            d.text((x+8,y+312),f"높이 {r['dimensionsGameUnits']['height']:.3f} · {r['triangles']:,} tris",font=font(13),fill='#61757a')
        name=f'{prefix}-{start+1:03d}-{start+len(selected):03d}.jpg';canvas.save(folder/name,quality=92);result.append(name)
    return result

def publish_all(jobs,root,lib,out,run,sources,revision):
    baseline=json.loads((run/'baseline.json').read_text(encoding='utf-8'));before={r['path']:r for r in baseline['files']}
    allrows=[];checks=[];byfolder={};before_dir=out/'before';before_dir.mkdir(exist_ok=True)
    with zipfile.ZipFile(run/'original-people-animals.zip') as z:
        for j in jobs:
            p=root/j['path'];r=json.loads(p.with_suffix('.asset.json').read_text(encoding='utf-8'));base=root/j['folder'] if j['sub'] else lib
            assert r['assetId']==j['row']['assetId'] and r['refinementRevision']==revision
            check=validate_glb(p);mesh,doc=read_mesh(p);vs=np.asarray([t[:3] for ts in mesh.tris.values() for t in ts]).reshape(-1,3)
            assert r['fileSHA256']==digest(p) and r['geometrySHA256']==geometry_hash(mesh)
            assert r['fileSHA256']!=before[j['path']]['sha256'],j['path']
            old_spec=json.loads(z.read(j['path'].replace('.glb','.asset.json')))
            assert r['geometrySHA256']!=old_spec['geometrySHA256'],(j['path'],'geometry unchanged')
            dims=vs.max(0)-vs.min(0);assert np.allclose(dims,[r['dimensionsGameUnits'][x] for x in ('width','height','depth')],atol=5.1e-5)
            nodes={n['name']:n['translation'] for n in doc['nodes'] if 'mesh' not in n};assert nodes.keys()==r['anchors'].keys()
            for key,a in r['anchors'].items():
                assert np.allclose(a['position'],nodes[key]) and np.isfinite(a['position']).all()
                if a.get('kind')=='ground-contact':assert abs(a['position'][1])<1e-6
                if a.get('kind')=='hand-grip-reference':assert float(np.linalg.norm(vs-np.asarray(a['position']),axis=1).min())<.09
            for key in ('preview','sidePreview'):
                with Image.open(base/r[key]) as im:assert im.size==(640,640) and np.asarray(im).std()>7
            assert all(m.get('alphaMode','OPAQUE')=='OPAQUE' for m in doc['materials'])
            old_preview=(root/j['folder']/j['row']['preview']) if j['sub'] else lib/j['row']['preview']
            old_png=before_dir/(p.stem+'.png');old_png.write_bytes(z.read(old_preview.relative_to(root).as_posix()))
            rr={**r,'groupKind':j['group'],'glb':p.relative_to(out).as_posix() if p.is_relative_to(out) else Path(__import__('os').path.relpath(p,out)).as_posix(),
                'preview':Path(__import__('os').path.relpath(base/r['preview'],out)).as_posix(),'sidePreview':Path(__import__('os').path.relpath(base/r['sidePreview'],out)).as_posix(),
                'beforePreview':old_png.relative_to(out).as_posix(),'libraryPath':j['path']}
            allrows.append(rr);byfolder.setdefault(j['folder'],[]).append(r)
            checks.append({'assetId':r['assetId'],'path':j['path'],'family':j['group'],'status':'pass','changed':True,'triangles':r['triangles'],
                'binary':check,'hashes':'pass','anchors':'pass','frontAndSidePreviews':'pass','beforeSHA256':before[j['path']]['sha256'],'afterSHA256':r['fileSHA256']})
    assert len(checks)==448 and len({r['geometrySHA256'] for r in allrows})==448
    # Refresh existing manifests, CSV files and embedded gallery data in place.
    for folder,rows in byfolder.items():
        d=root/folder;path=d/'manifest.json';manifest=json.loads(path.read_text(encoding='utf-8'))
        manifest.update({'assets':rows,'assetCount':len(rows),'refinementRevision':revision,'totalTriangles':sum(r['triangles'] for r in rows),'totalGLBBytes':sum(r['bytes'] for r in rows)})
        write(path,manifest)
        csvpath=d/'catalog.csv'
        if csvpath.exists():
            fields=['assetId','number','koreanName','variant','variantName','group','width','depth','height','triangles','glb','preview','sidePreview','refinementRevision']
            with csvpath.open('w',encoding='utf-8-sig',newline='') as f:
                w=csv.DictWriter(f,fields);w.writeheader()
                for r in rows:w.writerow({k:({**r,**r['dimensionsGameUnits']}).get(k,'') for k in fields})
        pagepath=d/'gallery.html'
        if pagepath.exists():
            page=pagepath.read_text(encoding='utf-8')
            page=re.sub(r'const rows=.*?;const esc=',lambda _: 'const rows='+json.dumps(rows,ensure_ascii=False,separators=(',',':'))+';const esc=',page,count=1,flags=re.S)
            if 'refinement-r2-link' not in page:
                rel=Path(__import__('os').path.relpath(out/'gallery.html',d)).as_posix()
                page=page.replace('</header>',f'<p id="refinement-r2-link"><a href="{rel}">2026-10-27 전체 448개 형태 보강 · 전후·측면 비교</a></p></header>',1)
            pagepath.write_text(page,encoding='utf-8')
        if d.name.startswith('expansion-'):
            names=sheets(d,rows,d,manifest.get('collection','형태 보강'))
            master=Image.new('RGB',(1920,math.ceil(len(names)/5)*274),'#f2efe7')
            for i,name in enumerate(names):
                with Image.open(d/name) as im:im.thumbnail((384,274));master.paste(im,(i%5*384,i//5*274))
            master.save(d/'overview-all.jpg',quality=93)
        notice='\n\n## 2026-10-27 형태 보강\n\n현재 GLB·사양·미리보기는 전체 보강본입니다. 원본 보존/생성 당시 검사 보고서는 역사 기록이며, 최신 전체 검증과 전후·측면 비교는 [통합 검토 갤러리]('+Path(__import__('os').path.relpath(out/'gallery.html',d)).as_posix()+')를 참조하세요. 최신 재생성 명령은 통합 갤러리의 README에 있습니다. 정적 저폴리곤이며 애니메이션과 종 동정 인증은 포함하지 않습니다.\n'
        readme=d/'README.md';text=readme.read_text(encoding='utf-8') if readme.exists() else '# 사람·동물 에셋\n'
        if '## 2026-10-27 형태 보강' not in text:readme.write_text(text+notice,encoding='utf-8')
    # Reuse meaningful exported anatomy and face-occlusion checks on the rebuilt collections.
    import build_character132 as chars,build_animal160 as animals
    chars.review(chars.OUT,byfolder[chars.OUT.relative_to(root).as_posix()],chars.catalog())
    animals.review(animals.OUT,byfolder[animals.OUT.relative_to(root).as_posix()],animals.catalog())
    chars.scale_sheet(byfolder[chars.OUT.relative_to(root).as_posix()]);animals.scale_sheets(byfolder[animals.OUT.relative_to(root).as_posix()])
    import runpy
    runpy.run_path(str(animals.OUT/'source/review_animal160_visual.py'),run_name='refinement_visual')
    # All models are visible at readable size, with an independent lateral view.
    sheetnames=[]
    for group in ('characters','animals'):
        rows=[r for r in allrows if r['groupKind']==group]
        sheetnames+=sheets(out,rows,out,'인물 정면·측면' if group=='characters' else '동물 정면·측면',prefix=group,sides=True)
    report={'revision':revision,'allPassed':True,'assetCount':448,'characters':276,'animals':172,'geometryUniqueCount':448,
        'modifiedFiles':448,'checks':checks,'sourceReferences':[{'title':t,'url':u} for t,u in sources],
        'limitations':'Static faceted original meshes; common-name representative morphology, not photorealism or specimen-level anatomy certification. Automated structure/anchor/anatomy contracts plus visual contact-sheet review. No rig, animation, AI, physics or production deployment.'}
    write(out/'validation-report.json',report);write(run/'full-readback.json',report)
    write(out/'manifest.json',{'revision':revision,'assetCount':448,'assets':allrows,'reviewSheets':sheetnames})
    gallery(out,allrows,sheetnames,sources)
    # Representative comparison sheet, not a claim of matched physical camera scale.
    selected=[allrows[i] for i in [0,3,6,9,12,24,46,116,252,264,276,279,280,281,283,285,288,289,292,298,308,328,352,366,383,400,420,431,435,439]]
    canvas=Image.new('RGB',(1600,70+math.ceil(len(selected)/4)*365),'#f2efe7');d=ImageDraw.Draw(canvas)
    d.text((20,18),'형태 보강 전 → 후 · 자동 화면 맞춤 / 실제 크기 비교 아님',font=font(24),fill='#344b63')
    for i,r in enumerate(selected):
        x=i%4*400;y=70+i//4*365
        for k,key in enumerate(('beforePreview','preview')):
            with Image.open(out/r[key]) as im:im.thumbnail((195,285));canvas.paste(im,(x+k*200+(200-im.width)//2,y))
        d.text((x+12,y+287),'이전                 보강',font=font(16),fill='#61757a')
        d.text((x+8,y+316),r['koreanName'][:24],font=font(17),fill='#344b63')
    canvas.save(out/'before-after.jpg',quality=94)
    print(json.dumps({'allPassed':True,'count':448,'characters':276,'animals':172,'reviewSheets':len(sheetnames)},ensure_ascii=False),flush=True)

def gallery(out,rows,sheetnames,sources):
    page='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>인물·동물 448개 형태 보강</title><style>body{font:15px Malgun Gothic,system-ui;background:#f2efe7;color:#344b63;margin:0}header{padding:24px 4vw;background:#fffaf1}h1{font-size:26px}p{line-height:1.7}input,select,button{padding:11px;border:1px solid #bdcbc5;border-radius:8px;background:white;margin:4px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(440px,1fr));gap:18px;padding:20px 4vw}article{background:white;border-radius:12px;padding:16px}figure{margin:0;text-align:center}img{width:100%;display:block}.views{display:grid;grid-template-columns:repeat(3,1fr)}small{color:#61757a}a{color:#277782}details{margin:12px 0}</style><header><h1>인물 276개 · 동물 172개 형태 보강</h1><p>2026-10-27 · 모든 기존 GLB 경로와 ID 유지 · 밝은 불투명 저폴리곤<br>인물: 연령별 머리 비율·둥근 어깨·관절·가늘어지는 팔다리·손발. 동물: 굽힌 뒷다리·작은 눈·연속 목/꼬리·조류의 목과 깃·곡선 나비 날개·수중 생물 실루엣.<br>정적 메시이며 가상 마스코트는 고유 형태를 유지했습니다. 각 그림은 화면 맞춤으로 확대됩니다. 실제 크기는 치수와 축척 시트를 확인하세요.</p><p><a href="before-after.jpg">대표 전후 비교</a> · <a href="validation-report.json">448개 전체 검사</a> · <a href="README.md">변경·제약·재생성 안내</a></p><input id="q" placeholder="이름·유형·파일명 검색"><select id="g"><option value="all">전체 448개</option><option value="characters">인물 276개</option><option value="animals">동물 172개</option></select><span id="count"></span><details><summary>전체 정면·측면 비교 시트</summary>__SHEETS__</details><details><summary>형태 참고 자료</summary>__SOURCES__</details><button id="prev">이전</button><span id="page"></span><button id="next">다음</button></header><main id="grid"></main><script>const rows=__DATA__;let page=0;const $=s=>document.querySelector(s),esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));function show(){const q=$('#q').value.toLowerCase(),g=$('#g').value,a=rows.filter(r=>(g==='all'||r.groupKind===g)&&(r.koreanName+' '+r.variantName+' '+r.assetId+' '+r.group).toLowerCase().includes(q));page=Math.min(page,Math.max(0,Math.ceil(a.length/24)-1));$('#count').textContent=a.length+'개';$('#page').textContent=(page+1)+' / '+Math.max(1,Math.ceil(a.length/24));$('#prev').disabled=page===0;$('#next').disabled=(page+1)*24>=a.length;$('#grid').innerHTML=a.slice(page*24,page*24+24).map(r=>`<article><h2>${esc(r.koreanName)}</h2><small>${esc(r.variantName)} · ${esc(r.group||r.groupKind)}</small><div class="views">${[['beforePreview','이전'],['preview','보강'],['sidePreview','보강 측면']].map(([k,t])=>`<figure><img loading="lazy" src="${r[k]}" alt="${esc(r.koreanName)} ${t}"><figcaption>${t}</figcaption></figure>`).join('')}</div><p>${esc(r.designFeatures.join(' · '))}</p><small>W ${r.dimensionsGameUnits.width.toFixed(3)} × D ${r.dimensionsGameUnits.depth.toFixed(3)} × H ${r.dimensionsGameUnits.height.toFixed(3)} · ${r.triangles.toLocaleString()} tris</small><p><a href="${r.glb}" download>GLB</a> · <a href="${r.glb.replace('.glb','.asset.json')}">사양</a></p></article>`).join('')}$('#q').oninput=$('#g').onchange=()=>{page=0;show()};$('#prev').onclick=()=>{page--;show()};$('#next').onclick=()=>{page++;show()};show();</script></html>'''
    page=page.replace('동물: 굽힌 뒷다리·','동물: 종류별 지지축과 다리 자세·')
    page=page.replace('__DATA__',json.dumps(rows,ensure_ascii=False,separators=(',',':'))).replace('__SHEETS__',' · '.join(f'<a href="{n}">{html.escape(n)}</a>' for n in sheetnames)).replace('__SOURCES__',' · '.join(f'<a href="{u}">{html.escape(t)}</a>' for t,u in sources))
    (out/'gallery.html').write_text(page,encoding='utf-8')
