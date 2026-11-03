"""Package validated collection and optionally merge into the established asset folder."""
from pathlib import Path
import argparse, hashlib, json, shutil, sys, zipfile

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'outputs'/'nature-props'/'conifers-85'

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def link_collection(outputs):
    gallery=outputs/'world-expansion-gallery.html'
    marker='id="conifer-collection-link"'
    if gallery.exists():
        text=gallery.read_text(encoding='utf-8')
        if marker not in text:
            link='<p id="conifer-collection-link"><a href="nature-props/conifers-85/conifer-gallery.html">추가 침엽수 모음 · 85종류 × 2변형 · 170 GLB →</a></p>'
            gallery.write_text(text.replace('</header>',link+'</header>',1),encoding='utf-8')
    nature=outputs/'nature-props'/'manifest.json'
    if nature.exists():
        data=json.loads(nature.read_text(encoding='utf-8'))
        additions=[x for x in data.get('additionalCollections',[]) if x.get('id')!='conifers-85']
        additions.append({'id':'conifers-85','name':'침엽수 85종류 × 2변형','assetCount':170,
            'manifest':'conifers-85/manifest.json','gallery':'conifers-85/conifer-gallery.html'})
        data['additionalCollections']=additions
        data['assetCountIncludingAdditionalCollections']=data['assetCount']+sum(x['assetCount'] for x in additions)
        nature.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--merge-outputs',type=Path);p.add_argument('--zip',action='store_true');args=p.parse_args()
    manifest=json.loads((SOURCE/'manifest.json').read_text(encoding='utf-8'))
    validation=json.loads((SOURCE/'conifer-validation.json').read_text(encoding='utf-8'))
    assert manifest['assetCount']==170 and validation['allPassed']
    assert len(list(SOURCE.glob('*/*.glb')))==170
    files=[f for f in SOURCE.rglob('*') if f.is_file() and not any(x=='__pycache__' for x in f.parts) and not f.name.startswith('draft-')]
    # Add reciprocal navigation without changing the 192-model manifest's meaning.
    gallery=SOURCE/'conifer-gallery.html';text=gallery.read_text(encoding='utf-8')
    if 'id="parent-collection-link"' not in text:
        gallery.write_text(text.replace('</header>','<p id="parent-collection-link"><a href="../../world-expansion-gallery.html">기존 64유형 모델 갤러리 →</a></p></header>',1),encoding='utf-8')
    if args.merge_outputs:
        outputs=args.merge_outputs.resolve();assert outputs.is_dir() and outputs.name=='outputs'
        dest=outputs/'nature-props'/'conifers-85'
        conflicts=[str(f.relative_to(SOURCE)) for f in files if (dest/f.relative_to(SOURCE)).exists() and sha(f)!=sha(dest/f.relative_to(SOURCE))]
        assert not conflicts,('Refusing to overwrite different existing collection files',conflicts)
        for f in files:
            target=dest/f.relative_to(SOURCE);target.parent.mkdir(parents=True,exist_ok=True)
            if not target.exists():shutil.copy2(f,target)
        mismatches=[str(f.relative_to(SOURCE)) for f in files if sha(f)!=sha(dest/f.relative_to(SOURCE))]
        assert not mismatches,mismatches
        link_collection(outputs)
        report={'source':str(SOURCE),'destination':str(dest),'fileCount':len(files),'glbCount':170,
            'previewCount':len(list(dest.glob('*/*-preview.png'))),'specCount':len(list(dest.glob('*/*.asset.json'))),
            'allCopiedFilesSHA256Match':True,'existingCollectionFilesOverwritten':False}
        (dest/'collection-merge-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        (ROOT.parent/'conifer-collection-merge-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False,indent=2))
    else:link_collection(ROOT/'outputs')
    if args.zip:
        archive=ROOT.parent/'eduworld-conifers-85types-170models-v1.zip'
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in sorted(files):z.write(f,'conifers-85/'+f.relative_to(SOURCE).as_posix())
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None
            assert sum(n.endswith('.glb') for n in z.namelist())==170
            members=len(z.namelist())
        digest=sha(archive);archive.with_suffix('.zip.sha256').write_text(digest+'  '+archive.name+'\n',encoding='ascii')
        print(json.dumps({'zip':str(archive),'bytes':archive.stat().st_size,'members':members,'sha256':digest},indent=2,ensure_ascii=False))

if __name__=='__main__':main()
