"""Package 390 validated broadleaf assets and merge into the established library."""
from pathlib import Path
import argparse, hashlib, json, shutil, sys, zipfile

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'outputs'/'nature-props'/'broadleaves-130'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def link_collections(outputs):
    gallery=outputs/'world-expansion-gallery.html'
    marker='id="broadleaf-collection-link"'
    if gallery.exists():
        text=gallery.read_text(encoding='utf-8')
        if marker not in text:
            link='<p id="broadleaf-collection-link"><a href="nature-props/broadleaves-130/broadleaf-gallery.html">추가 활엽수 모음 · 130종류 × 3변형 · 390 GLB →</a></p>'
            gallery.write_text(text.replace('</header>',link+'</header>',1),encoding='utf-8')
    conifer=outputs/'nature-props'/'conifers-85'/'conifer-gallery.html'
    if conifer.exists():
        text=conifer.read_text(encoding='utf-8')
        if marker not in text:
            link='<p id="broadleaf-collection-link"><a href="../broadleaves-130/broadleaf-gallery.html">활엽수 130종류 · 390개 갤러리 →</a></p>'
            conifer.write_text(text.replace('</header>',link+'</header>',1),encoding='utf-8')
    nature=outputs/'nature-props'/'manifest.json'
    if nature.exists():
        data=json.loads(nature.read_text(encoding='utf-8'))
        additions=[x for x in data.get('additionalCollections',[]) if x.get('id')!='broadleaves-130']
        additions.append({'id':'broadleaves-130','name':'활엽수 130종류 × 3변형','assetCount':390,
            'manifest':'broadleaves-130/manifest.json','gallery':'broadleaves-130/broadleaf-gallery.html'})
        data['additionalCollections']=additions
        data['assetCountIncludingAdditionalCollections']=data['assetCount']+sum(x['assetCount'] for x in additions)
        nature.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--merge-outputs',type=Path);p.add_argument('--zip',action='store_true');a=p.parse_args()
    manifest=json.loads((SOURCE/'manifest.json').read_text(encoding='utf-8'));validation=json.loads((SOURCE/'broadleaf-validation.json').read_text(encoding='utf-8'))
    assert manifest['assetCount']==390 and validation['allPassed'] and len(list(SOURCE.glob('*/*.glb')))==390
    files=[f for f in SOURCE.rglob('*') if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('draft-')]
    if a.merge_outputs:
        outputs=a.merge_outputs.resolve();assert outputs.is_dir() and outputs.name=='outputs';dest=outputs/'nature-props'/'broadleaves-130'
        conflicts=[str(f.relative_to(SOURCE)) for f in files if (dest/f.relative_to(SOURCE)).exists() and sha(f)!=sha(dest/f.relative_to(SOURCE))]
        assert not conflicts,('Refusing to overwrite different preexisting broadleaf files',conflicts)
        for f in files:
            target=dest/f.relative_to(SOURCE);target.parent.mkdir(parents=True,exist_ok=True)
            if not target.exists():shutil.copy2(f,target)
        assert all(sha(f)==sha(dest/f.relative_to(SOURCE)) for f in files)
        link_collections(outputs)
        report={'source':str(SOURCE),'destination':str(dest),'fileCount':len(files),'glbCount':390,
            'previewCount':len(list(dest.glob('*/*-preview.png'))),'specCount':len(list(dest.glob('*/*.asset.json'))),
            'allCopiedFilesSHA256Match':True,'existingModelFilesOverwritten':False}
        (dest/'collection-merge-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        (ROOT.parent/'broadleaf-collection-merge-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False,indent=2))
    else:link_collections(ROOT/'outputs')
    if a.zip:
        archive=ROOT.parent/'eduworld-broadleaves-130types-390models-v1.zip'
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in sorted(files):z.write(f,'broadleaves-130/'+f.relative_to(SOURCE).as_posix())
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None and sum(n.endswith('.glb') for n in z.namelist())==390;members=len(z.namelist())
        digest=sha(archive);archive.with_suffix('.zip.sha256').write_text(digest+'  '+archive.name+'\n',encoding='ascii')
        print(json.dumps({'zip':str(archive),'bytes':archive.stat().st_size,'members':members,'sha256':digest},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
