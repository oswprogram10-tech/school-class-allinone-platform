"""Rebuild only affected mammals, preserving the preceding refinement snapshot."""
import argparse,hashlib,json,zipfile
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np
import build_refinement as b

RUN=b.ROOT.parents[1]/'.mece/runs/EW-ANIMAL-STANCE-20261027'
REV='2026-10-27-species-stance-r3'

def selected(j):
    if j['group']!='animals':return False
    if j['sub']:return j['row']['number']<=48 or j['row']['number'] in(52,53,54)
    return j['row']['slug'] in ('farmanimal','forestanimal')

def snapshot(jobs):
    RUN.mkdir(parents=True,exist_ok=True);archive=RUN/'before-stance-correction.zip'
    if archive.exists():return
    hashes={j['path']:hashlib.sha256((b.ROOT/j['path']).read_bytes()).hexdigest() for j in b.inventory()}
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for j in jobs:
            p=b.ROOT/j['path']
            for f in (p,p.with_suffix('.asset.json'),p.with_name(p.stem+'-preview.png'),p.with_name(p.stem+'-side.png')):z.write(f,f.relative_to(b.ROOT).as_posix())
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None
    (RUN/'baseline.json').write_text(json.dumps({'selected':[j['path'] for j in jobs],'hashes':hashes},indent=2),encoding='utf-8')

def verify():
    baseline=json.loads((RUN/'baseline.json').read_text());checks=[]
    jobs=b.inventory();affected={j['path'] for j in jobs if selected(j)}
    assert len(affected)==57
    for j in jobs:
        p=b.ROOT/j['path'];sha=hashlib.sha256(p.read_bytes()).hexdigest()
        if j['path'] not in affected:
            assert sha==baseline['hashes'][j['path']],('unrelated model changed',j['path']);continue
        assert sha!=baseline['hashes'][j['path']]
        m,doc=b.read_mesh(p);r=json.loads(p.with_suffix('.asset.json').read_text(encoding='utf-8'))
        assert r['anatomy']['legPostureRevision']==REV
        posture=r['anatomy']['legPosture'];nodes=r['anchors'];limbs=[]
        for limb in ('front.left','front.right','hind.left','hind.right'):
            root,knee,hock,end=[np.asarray(nodes[limb+'.'+k]['position']) for k in ('root','knee','hock','tip')]
            span=root[1]-nodes[limb+'.contact']['position'][1];assert span>0
            offsets=[]
            for q in (knee,hock):
                t=(root[1]-q[1])/(root[1]-end[1]);line=root*(1-t)+end*t
                offsets.append(float(abs(q[2]-line[2])/span))
            if posture in ('ungulate-standing','columnar-standing'):assert max(offsets)<.027,(r['assetId'],limb,offsets)
            if posture=='digitigrade-standing':assert max(offsets)<.10,(r['assetId'],limb,offsets)
            if posture=='folded-hind-rest' and limb.startswith('hind'):
                assert knee[2]>root[2] and hock[2]<root[2] and end[2]>hock[2]
            assert abs(nodes[limb+'.contact']['position'][1])<1e-6
            limbs.append({'limb':limb,'relativeSagittalOffsets':offsets,'contact':'pass'})
        checks.append({'path':j['path'],'assetId':r['assetId'],'koreanName':r['koreanName'],'posture':posture,'limbs':limbs})
    result={'allPassed':True,'modifiedModels':len(checks),'unchangedModels':len(jobs)-len(checks),'checks':checks,
        'method':'Actual exported joint nodes: deviation from root-to-foot support line, folded-hind ordering and ground contact. Art-directed thresholds, not clinical anatomical measurements.'}
    (RUN/'stance-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (b.OUT/'stance-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'allPassed':True,'modified':57,'preserved':391}),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--verify-only',action='store_true');p.add_argument('--sample',action='store_true');a=p.parse_args()
    jobs=[j for j in b.inventory() if selected(j)];assert len(jobs)==57;snapshot(jobs)
    if a.verify_only:verify();return
    if a.sample:jobs=[j for j in jobs if j['sub'] and j['row']['number'] in(3,5,9,10,11,41)]
    with ProcessPoolExecutor(max_workers=4) as pool:
        for i,f in enumerate(as_completed([pool.submit(b.create,j) for j in jobs]),1):
            j=f.result();print(f"{i}/{len(jobs)} {j['row']['slug']}",flush=True)
    if not a.sample:verify()
if __name__=='__main__':main()
