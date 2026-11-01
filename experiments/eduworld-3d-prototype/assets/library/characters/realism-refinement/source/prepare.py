"""Read-only baseline audit plus recoverable snapshot, before overwriting models."""
import hashlib,json,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[5]
LIB=ROOT/'assets/library'
PROJECT=ROOT.parents[1]
RUN=PROJECT/'.mece/runs/EW-PEOPLE-ANIMALS-20261027'
sys.path.insert(0,str(LIB/'characters/expansion-132x2/source'))
from world_common import validate_glb

def main():
    RUN.mkdir(parents=True,exist_ok=True)
    snapshot=RUN/'original-people-animals.zip'
    if snapshot.exists():
        print('Existing baseline preserved');return
    files=[p for g in ('characters','animals') for p in (LIB/g).rglob('*') if p.is_file() and '__pycache__' not in p.parts and 'realism-refinement' not in p.parts]
    records=[]
    for p in sorted(x for x in files if x.suffix=='.glb'):
        try:result=validate_glb(p);error=None
        except Exception as e:result=None;error=str(e)
        records.append({'path':p.relative_to(ROOT).as_posix(),'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'validation':result,'error':error})
    assert len(records)==448,len(records)
    with zipfile.ZipFile(snapshot,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for p in files:z.write(p,p.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(snapshot) as z:assert z.testzip() is None
    data={'count':len(records),'errors':sum(x['error'] is not None for x in records),'files':records,'catalogSHA256':hashlib.sha256((ROOT/'assets/asset-catalog.json').read_bytes()).hexdigest()}
    (RUN/'baseline.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    (RUN/'catalog-before.json').write_bytes((ROOT/'assets/asset-catalog.json').read_bytes())
    print(json.dumps({'count':len(records),'baselineErrors':data['errors'],'snapshot':str(snapshot)},ensure_ascii=False))
if __name__=='__main__':main()
