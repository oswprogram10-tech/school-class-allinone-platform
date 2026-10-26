"""Shared GLB authoring, readback validation, offline catalogue and safe packaging."""
import csv,hashlib,json,math,os,shutil,struct,zipfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from world_common import export_glb,validate_glb,render,font,Asset
from plant_geometry import read_mesh,geometry_hash

ROOT=Path(__file__).resolve().parents[1]
MATS=[{'name':'BodyAndFoliage','alphaMode':'OPAQUE','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.83}},
      {'name':'DetailsAndAccents','alphaMode':'OPAQUE','pbrMetallicRoughness':{'baseColorFactor':[1,1,1,1],'metallicFactor':0,'roughnessFactor':.72}}]

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def patch(path,extras,title):
    raw=path.read_bytes();jl=struct.unpack_from('<I',raw,12)[0];doc=json.loads(raw[20:20+jl]);doc['asset']['generator']=title
    for target in(doc['asset']['extras'],doc['meshes'][0]['extras']):target.update(extras)
    for name,a in extras['anchors'].items():
        doc['scenes'][0]['nodes'].append(len(doc['nodes']));doc['nodes'].append({'name':name,'translation':a['position'],'extras':{k:v for k,v in a.items() if k!='position'}})
    data=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode();data+=b' '*(-len(data)%4);tail=raw[20+jl:]
    path.write_bytes(struct.pack('<4sII',b'glTF',2,20+len(data)+len(tail))+struct.pack('<I4s',len(data),b'JSON')+data+tail)
    return doc['asset']['extras']

def write_asset(s,v,model,envelope,out,namespace,title,variant_name):
    model.finish(envelope);tri=sum(len(ts) for ts in model.tris.values());assert 40<=tri<20000,(s['number'],s['form'],tri)
    out=Path(out);folder=out/f"{s['number']:03d}-{s['slug']}";folder.mkdir(parents=True,exist_ok=True)
    aid=f"ew3d-{namespace}-{s['slug']}-{v+1:03d}-v1";glb=folder/(aid+'.glb');png=folder/(aid+'-preview.png')
    export_glb(model,str(glb),{'assetId':aid,'koreanName':s['koreanName'],'englishName':s['scientificName'],
        'category':namespace,'colorTreatment':'bright opaque low-poly, linear vertex colors, no external texture'},MATS)
    meta=patch(glb,{'catalogNumber':s['number'],'scientificName':s['scientificName'],'form':s['form'],
        'variant':v+1,'variantName':variant_name,'anchors':model.anchors,'regions':model.regions,
        'requestedEnvelopeGameUnitsXYZ':[envelope[0],envelope[2],envelope[1]],'appliedScale':model.fit_scale,
        'source':'original procedural geometry in bundled source files; no third-party mesh or image texture',
        'animation':'none; static mesh','placement':s['placement'],'placementNotes':model.notes,
        'collisionRecommendation':'host-supplied hull or trigger; foliage may use no collision',
        'botanicalFidelity':'stylized identification cues; not specimen-level botanical verification'},title)
    validation=validate_glb(glb);actual,doc=read_mesh(glb)
    render(actual,png,width=640,yaw=-35,pitch=30 if s['placement']=='water-surface' else 23)
    row={**s,'variant':v+1,'variantName':variant_name,'assetId':aid,'glb':glb.relative_to(out).as_posix(),
        'preview':png.relative_to(out).as_posix(),'dimensionsGameUnits':meta['nominalDimensionsGameUnits'],
        'triangles':tri,'bytes':glb.stat().st_size,'anchors':model.anchors,'regions':model.regions,
        'notes':model.notes,'geometrySHA256':geometry_hash(actual),'fileSHA256':digest(glb),
        'validation':validation,'appliedScale':model.fit_scale}
    glb.with_suffix('.asset.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"{s['number']:03d}-{v+1:03d} {s['slug']:42s} {tri:6,d} tris",flush=True)
    return row

def read_rows(out,types):
    rows=[]
    for s in types:
        paths=sorted((out/f"{s['number']:03d}-{s['slug']}").glob('*.asset.json'));assert len(paths)==s['variantCount'],(s['number'],len(paths),s['variantCount'])
        rows.extend(json.loads(p.read_text(encoding='utf-8')) for p in paths)
    return rows

def review(out,rows,types):
    checks=[]
    for r in rows:
        path=out/r['glb'];validate_glb(path);m,doc=read_mesh(path)
        assert r['fileSHA256']==digest(path) and r['geometrySHA256']==geometry_hash(m)
        assert 40<=r['triangles']<20000 and sum(len(ts) for ts in m.tris.values())==r['triangles']
        nodes={n['name']:n['translation'] for n in doc['nodes'] if 'mesh' not in n}
        assert set(nodes)==set(r['anchors'])
        for name,a in r['anchors'].items():assert np.allclose(a['position'],nodes[name])
        assert all(x.get('alphaMode','OPAQUE')=='OPAQUE' for x in doc['materials'])
        with Image.open(out/r['preview']) as im:assert im.size==(640,640) and np.asarray(im).std()>7
        checks.append({'number':r['number'],'variant':r['variant'],'binary':'pass','hashes':'pass','anchors':'pass','preview':'pass'})
    assert len(rows)==sum(t['variantCount'] for t in types)
    assert len({r['geometrySHA256'] for r in rows})==len(rows)
    for s in types:
        selected=[r for r in rows if r['number']==s['number']]
        assert len(selected)==s['variantCount'] and {r['variant'] for r in selected}==set(range(1,s['variantCount']+1))
    result={'allPassed':True,'typeCount':len(types),'assetCount':len(rows),'uniqueGeometryCount':len(rows),
        'scope':'GLB buffers/indices, finite geometry, normals/winding, opaque colors, bounded centered grounding, raw game units, anchor nodes, hashes, expected distinct variant counts, PNG dimensions/content',
        'limitations':'representative visual review; no runtime physics/performance/animation or botanical specimen certification','checks':checks}
    (out/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')

def publish(out,types,title,readme,source_files,review_fn=None):
    out=Path(out);rows=read_rows(out,types);(review_fn or review)(out,rows,types);sheets=[]
    for start in range(0,len(rows),12):
        selected=rows[start:start+12];sheet=Image.new('RGB',(1280,70+math.ceil(len(selected)/4)*290),'#f2efe7');d=ImageDraw.Draw(sheet)
        d.text((22,17),title+f" · {start+1:03d}–{start+len(selected):03d}",font=font(24),fill='#344b63')
        for i,r in enumerate(selected):
            x=i%4*320;y=70+i//4*290
            with Image.open(out/r['preview']) as im:im.thumbnail((310,225));sheet.paste(im,(x+(320-im.width)//2,y))
            d.text((x+8,y+222),f"{r['number']:03d}·{r['variant']:03d} {r['koreanName'][:20]}",font=font(15),fill='#344b63')
            d.text((x+8,y+247),r['variantName'][:23] if r.get('kind') in('furniture','vehicle','character') else r['scientificName'][:42],font=font(13 if r.get('kind') in('furniture','vehicle','character') else 11),fill='#61757A')
            d.text((x+8,y+268),f"높이 {r['dimensionsGameUnits']['height']:.2f} · {r['triangles']:,} tris",font=font(12),fill='#61757A')
        name=f'overview-{start+1:03d}-{start+len(selected):03d}.jpg';sheet.save(out/name,quality=94);sheets.append(name)
    master=Image.new('RGB',(1920,math.ceil(len(sheets)/5)*282),'#f2efe7')
    for i,name in enumerate(sheets):
        with Image.open(out/name) as im:im.thumbnail((384,282));master.paste(im,(i%5*384,i//5*282))
    master.save(out/'overview-all.jpg',quality=93)
    manifest={'collection':title,'typeCount':len(types),'assetCount':len(rows),'staticOnly':True,
        'units':'EduWorld game units','metersPerGameUnit':None,'upAxis':'+Y','frontAxis':'+Z',
        'totalTriangles':sum(r['triangles'] for r in rows),'totalGLBBytes':sum(r['bytes'] for r in rows),'overviews':sheets,'assets':rows}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    fields=['number','koreanName','scientificName','group','form','variant','variantName','placement','width','depth','height','triangles','glb','preview']
    with (out/'catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:w.writerow({**{k:r[k] for k in fields if k in r},**r['dimensionsGameUnits']})
    groups=list(dict.fromkeys(t['group'] for t in types))
    page='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITLE__</title><style>body{margin:0;background:#f2efe7;color:#344b63;font-family:Malgun Gothic,system-ui}header{padding:24px 4vw;background:#fffaf1}h1{font-size:26px}p{line-height:1.6}input,select{padding:11px;border:1px solid #bdcbc5;border-radius:8px;background:white;margin:4px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:18px;padding:24px 4vw}article{background:white;border-radius:12px;overflow:hidden}img{width:100%;display:block}section{padding:2px 16px 14px}h2{font-size:18px}small{color:#627981}a{color:#277782}.note{max-width:1100px;font-size:14px}</style><header><h1>__TITLE__</h1><p>__COUNT__개 정적 GLB · 기존 EduWorld 게임 단위 · 밝은 불투명 저폴리곤</p><p class="note">형태와 용도를 단순화한 게임 에셋입니다. 개별 미리보기는 화면 맞춤 확대이며 실제 비율은 치수와 동일 축척 비교를 확인하세요. 수생식물의 water-surface 노드를 게임의 물 높이에 맞추면 매달린 뿌리가 물속에 들어갑니다. 식생·가구의 실제 상호작용 및 물리·바람은 게임에서 연결합니다.</p><input id="q" placeholder="번호·이름·학명·형태 검색"><select id="g"><option value="all">전체 분류</option>__GROUPS__</select><span id="count"></span><p><a href="README.md">제작 사양</a> · <a href="catalog.csv">전체 CSV</a> · <a href="overview-all.jpg">전체 비교</a> · <a href="scale-review.png">동일 축척 비교</a> __RESEARCH__ · <a href="../../world-expansion-gallery.html">기존 에셋</a></p></header><main id="grid"></main><script>const rows=__DATA__;const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));function show(){let q=document.querySelector('#q').value.toLowerCase(),g=document.querySelector('#g').value,a=rows.filter(r=>(g==='all'||r.group===g)&&(r.number+' '+r.koreanName+' '+r.scientificName+' '+r.form+' '+r.variantName).toLowerCase().includes(q));document.querySelector('#count').textContent=a.length+'개';document.querySelector('#grid').innerHTML=a.map(r=>`<article><img loading="lazy" src="${r.preview}" alt="${esc(r.koreanName)}"><section><small>${String(r.number).padStart(3,'0')} · ${String(r.variant).padStart(3,'0')} · ${esc(r.group)}</small><h2>${esc(r.koreanName)}</h2><small>${esc(r.scientificName)}</small><p>${esc(r.variantName)}<br>${esc(r.visualSignature||r.form)}</p><small>${r.dimensionsGameUnits.width.toFixed(2)} × ${r.dimensionsGameUnits.depth.toFixed(2)} × ${r.dimensionsGameUnits.height.toFixed(2)} 단위 · ${r.triangles.toLocaleString()} tris</small><p><a href="${r.glb}" download>GLB</a> · <a href="${r.preview}" target="_blank">미리보기</a> · <a href="${r.glb.replace('.glb','.asset.json')}">사양</a></p></section></article>`).join('')}document.querySelector('#q').oninput=show;document.querySelector('#g').onchange=show;show();</script></html>'''
    page=page.replace('__TITLE__',title).replace('__COUNT__',str(len(rows))).replace('__GROUPS__',''.join(f'<option>{g}</option>' for g in groups)).replace('__DATA__',json.dumps(rows,ensure_ascii=False)).replace('__RESEARCH__',' · <a href="plant-research-table.md">352종류 조사 표</a>' if (out/'plant-research-table.md').exists() else '')
    (out/'gallery.html').write_text(page,encoding='utf-8')
    (out/'README.md').write_text(readme+f"\n\n총 {len(rows)} GLB / {manifest['totalTriangles']:,} 삼각형 / {manifest['totalGLBBytes']/1048576:.2f} MiB.\n",encoding='utf-8')
    src=out/'source';src.mkdir(exist_ok=True)
    for name in source_files:shutil.copy2(Path(__file__).parent/name,src/name)
    print(f"PUBLISHED {len(rows)} assets; {manifest['totalTriangles']:,} triangles; {manifest['totalGLBBytes']/1048576:.2f} MiB",flush=True)
    return rows

def scale_review(out,rows,numbers):
    m=Asset(0);offset=.65
    for num in numbers:
        r=next(r for r in rows if r['number']==num and r['variant']==1);part,_=read_mesh(out/r['glb']);w=r['dimensionsGameUnits']['width'];offset+=w/2+.12;m.merge(part,(offset,0,0));offset+=w/2+.15
    m.box((0,.9,0),(.12,1.8,.12),'D2B68D');render(m,out/'scale-review.png',width=2400,yaw=0,pitch=12)
    with Image.open(out/'scale-review.png') as im:
        arr=np.asarray(im);ys,xs=np.where(np.any(abs(arr.astype(float)-[242,239,231])>18,axis=2));crop=im.crop((0,max(0,int(ys.min())-25),2400,min(im.height,int(ys.max())+25)))
        canvas=Image.new('RGB',(2400,crop.height+60),'#f2efe7');canvas.paste(crop,(0,55));d=ImageDraw.Draw(canvas);d.text((20,12),'동일 축척 · 왼쪽 막대 높이 1.8 게임 단위',font=font(27),fill='#344b63');canvas.save(out/'scale-review.png')

def merge_and_zip(out,category,collection_id,archive_name,merge_outputs=None,zip_output=False):
    manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'));validation=json.loads((out/'validation.json').read_text(encoding='utf-8'));assert validation['allPassed']
    files=[p for p in out.rglob('*') if p.is_file() and '__pycache__' not in p.parts and not p.name.startswith('draft-') and p.name!='collection-merge-report.json']
    outputs=Path(merge_outputs) if merge_outputs else ROOT/'outputs'
    if merge_outputs:
        assert outputs.resolve().is_dir() and outputs.name=='outputs';dest=outputs/category/collection_id
        conflicts=[str(f.relative_to(out)) for f in files if (dest/f.relative_to(out)).exists() and digest(f)!=digest(dest/f.relative_to(out))]
        assert not conflicts,('Refusing to overwrite differing preexisting files',conflicts)
        for f in files:
            target=dest/f.relative_to(out);target.parent.mkdir(parents=True,exist_ok=True)
            if not target.exists():shutil.copy2(f,target)
        assert all(digest(f)==digest(dest/f.relative_to(out)) for f in files)
        report={'source':str(out),'destination':str(dest),'fileCount':len(files),'glbCount':manifest['assetCount'],
            'previewCount':len(list(dest.glob('*/*-preview.png'))),'specCount':len(list(dest.glob('*/*.asset.json'))),
            'allCopiedFilesSHA256Match':True,'existingModelFilesOverwritten':False}
        (dest/'collection-merge-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False),flush=True)
    marker=f'id="{collection_id}-link"';gallery=outputs/'world-expansion-gallery.html'
    if gallery.exists():
        text=gallery.read_text(encoding='utf-8')
        if marker not in text:gallery.write_text(text.replace('</header>',f'<p {marker}><a href="{category}/{collection_id}/gallery.html">{manifest["collection"]} · {manifest["assetCount"]} GLB →</a></p></header>',1),encoding='utf-8')
    for rel in('flowers-groundcovers/flower-gallery.html','broadleaves-130/broadleaf-gallery.html','conifers-85/conifer-gallery.html'):
        old=outputs/'nature-props'/rel
        if old.exists():
            text=old.read_text(encoding='utf-8');href=Path(os.path.relpath(outputs/category/collection_id/'gallery.html',old.parent)).as_posix()
            if marker not in text:old.write_text(text.replace('</header>',f'<p {marker}><a href="{href}">{manifest["collection"]} · {manifest["assetCount"]} GLB →</a></p></header>',1),encoding='utf-8')
    group_manifest=outputs/category/'manifest.json'
    if group_manifest.exists():
        data=json.loads(group_manifest.read_text(encoding='utf-8'));extra=[x for x in data.get('additionalCollections',[]) if x.get('id')!=collection_id]
        extra.append({'id':collection_id,'name':manifest['collection'],'assetCount':manifest['assetCount'],'manifest':collection_id+'/manifest.json','gallery':collection_id+'/gallery.html'});data['additionalCollections']=extra;data['assetCountIncludingAdditionalCollections']=data['assetCount']+sum(x['assetCount'] for x in extra);group_manifest.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    if zip_output:
        archive=ROOT.parent/archive_name
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in sorted(files):z.write(f,collection_id+'/'+f.relative_to(out).as_posix())
        with zipfile.ZipFile(archive) as z:assert z.testzip() is None and sum(n.endswith('.glb') for n in z.namelist())==manifest['assetCount']
        sha=digest(archive);archive.with_suffix('.zip.sha256').write_text(sha+'  '+archive.name+'\n',encoding='ascii');print(json.dumps({'zip':str(archive),'bytes':archive.stat().st_size,'sha256':sha}),flush=True)
