"""Package and merge the complete, validated 702-model collection without conflicts."""
import argparse,hashlib,json,shutil,sys,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'outputs'/'nature-props'/'flowers-groundcovers'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def link_collections(outputs):
    marker='id="flower-groundcover-collection-link"'
    targets=[(outputs/'world-expansion-gallery.html','nature-props/flowers-groundcovers/flower-gallery.html'),
        (outputs/'nature-props'/'broadleaves-130'/'broadleaf-gallery.html','../flowers-groundcovers/flower-gallery.html'),
        (outputs/'nature-props'/'conifers-85'/'conifer-gallery.html','../flowers-groundcovers/flower-gallery.html')]
    for path,href in targets:
        if path.exists():
            text=path.read_text(encoding='utf-8')
            if marker not in text:
                link=f'<p {marker}><a href="{href}">꽃·지피식물 351종류 × 2변형 · 702 GLB →</a></p>'
                path.write_text(text.replace('</header>',link+'</header>',1),encoding='utf-8')
    nature=outputs/'nature-props'/'manifest.json'
    if nature.exists():
        data=json.loads(nature.read_text(encoding='utf-8'))
        extra=[x for x in data.get('additionalCollections',[]) if x.get('id')!='flowers-groundcovers']
        extra.append({'id':'flowers-groundcovers','name':'꽃·지피식물 351종류 × 2변형','assetCount':702,
            'manifest':'flowers-groundcovers/manifest.json','gallery':'flowers-groundcovers/flower-gallery.html'})
        data['additionalCollections']=extra;data['assetCountIncludingAdditionalCollections']=data['assetCount']+sum(x['assetCount'] for x in extra)
        nature.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser();p.add_argument('--zip',action='store_true');p.add_argument('--merge-outputs',type=Path);a=p.parse_args()
    manifest=json.loads((SOURCE/'manifest.json').read_text(encoding='utf-8'));validation=json.loads((SOURCE/'flower-validation.json').read_text(encoding='utf-8'))
    assert manifest['assetCount']==702 and manifest['typeCount']==351 and validation['allPassed']
    assert len(list(SOURCE.glob('*/*.glb')))==702
    files=[f for f in SOURCE.rglob('*') if f.is_file() and '__pycache__' not in f.parts and not f.name.startswith('draft-') and f.name!='collection-merge-report.json']
    if a.merge_outputs:
        outputs=a.merge_outputs.resolve();assert outputs.is_dir() and outputs.name=='outputs'
        dest=outputs/'nature-props'/'flowers-groundcovers'
        conflicts=[str(f.relative_to(SOURCE)) for f in files if (dest/f.relative_to(SOURCE)).exists() and sha(f)!=sha(dest/f.relative_to(SOURCE))]
        assert not conflicts,('Refusing to overwrite differing files',conflicts)
        for f in files:
            target=dest/f.relative_to(SOURCE);target.parent.mkdir(parents=True,exist_ok=True)
            if not target.exists():shutil.copy2(f,target)
        assert all(sha(f)==sha(dest/f.relative_to(SOURCE)) for f in files)
        link_collections(outputs)
        report={'source':str(SOURCE),'destination':str(dest),'fileCount':len(files),'glbCount':702,
            'previewCount':len(list(dest.glob('*/*-preview.png'))),'specCount':len(list(dest.glob('*/*.asset.json'))),
            'allCopiedFilesSHA256Match':True,'existingModelFilesOverwritten':False}
        (dest/'collection-merge-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        (ROOT.parent/'flower-collection-merge-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=False,indent=2))
    else:link_collections(ROOT/'outputs')
    if a.zip:
        archive=ROOT.parent/'eduworld-flowers-groundcovers-351types-702models-v1.zip'
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in sorted(files):z.write(f,'flowers-groundcovers/'+f.relative_to(SOURCE).as_posix())
        with zipfile.ZipFile(archive) as z:
            assert z.testzip() is None and sum(n.endswith('.glb') for n in z.namelist())==702
            members=len(z.namelist())
        digest=sha(archive);archive.with_suffix('.zip.sha256').write_text(digest+'  '+archive.name+'\n',encoding='ascii')
        print(json.dumps({'zip':str(archive),'bytes':archive.stat().st_size,'members':members,'sha256':digest},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
