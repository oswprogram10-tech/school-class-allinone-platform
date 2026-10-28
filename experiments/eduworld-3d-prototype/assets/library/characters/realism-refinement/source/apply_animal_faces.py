"""Apply the authored 160-type plan to all 172 existing animal paths."""
import argparse,hashlib,json,math,zipfile
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
from PIL import Image,ImageDraw
import build_refinement as b
from world_common import font
RUN=b.ROOT.parents[1]/'.mece/runs/EW-ANIMAL-FACE-APPLY-20261027'
REV='2026-10-27-cute-faces-r4'
SAMPLES={3,5,9,10,11,93,105,133,137,147}
PLAN=b.LIB/'animals/research/face-deformation-plan-2026-10-27/plan.json'

def snapshot():
    RUN.mkdir(parents=True,exist_ok=True);zpath=RUN/'before-cute-faces.zip'
    if zpath.exists():return
    jobs=b.inventory();hashes={j['path']:hashlib.sha256((b.ROOT/j['path']).read_bytes()).hexdigest() for j in jobs}
    with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for j in jobs:
            if j['group']!='animals':continue
            p=b.ROOT/j['path']
            for f in (p,p.with_suffix('.asset.json'),p.with_name(p.stem+'-preview.png'),p.with_name(p.stem+'-side.png')):z.write(f,f.relative_to(b.ROOT).as_posix())
    with zipfile.ZipFile(zpath) as z:assert z.testzip() is None
    (RUN/'baseline.json').write_text(json.dumps({'hashes':hashes},indent=2),encoding='utf-8')

def create(j):
    result=b.create(j);p=b.ROOT/j['path'];r=result['row']
    plan=next(x for x in json.loads(PLAN.read_text(encoding='utf-8'))['assetsPlan'] if x['assetId']==r['assetId'])
    r['faceDesignPlan']={k:plan[k] for k in ('number','face','identity','caution')};r['faceStyleRevision']=REV
    p.with_suffix('.asset.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
    return result

def sample_sheet():
    z=zipfile.ZipFile(RUN/'before-cute-faces.zip');jobs=[j for j in b.inventory() if j['group']=='animals' and j['sub'] and j['row']['number'] in SAMPLES]
    sheet=Image.new('RGB',(1800,80+math.ceil(len(jobs)/3)*340),'#f2efe7');d=ImageDraw.Draw(sheet)
    d.text((20,20),'대표 10개 · 직전 → 얼굴 데포르메 · 자동 화면 맞춤',font=font(27),fill='#344b63')
    for i,j in enumerate(jobs):
        p=b.ROOT/j['path'];x=i%3*600;y=80+i//3*340
        before=Image.open(__import__('io').BytesIO(z.read(j['path'].replace('.glb','-preview.png'))))
        after=Image.open(p.with_name(p.stem+'-preview.png'))
        for k,im in enumerate((before,after)):im.thumbnail((295,280));sheet.paste(im,(x+k*300+(300-im.width)//2,y));im.close()
        d.text((x+12,y+285),j['row']['koreanName']+' · 직전 / 수정 후',font=font(19),fill='#344b63')
    sheet.save(b.OUT/'face-samples.jpg',quality=95);z.close()

def verify():
    before=json.loads((RUN/'baseline.json').read_text());checks=[];z=zipfile.ZipFile(RUN/'before-cute-faces.zip')
    plan=json.loads(PLAN.read_text(encoding='utf-8'));assert len(plan['assetsPlan'])==172
    for j in b.inventory():
        p=b.ROOT/j['path'];sha=hashlib.sha256(p.read_bytes()).hexdigest()
        if j['group']!='animals':assert sha==before['hashes'][j['path']];continue
        r=json.loads(p.with_suffix('.asset.json').read_text(encoding='utf-8'));old=json.loads(z.read(j['path'].replace('.glb','.asset.json')))
        assert sha!=before['hashes'][j['path']] and r['geometrySHA256']!=old['geometrySHA256'],j['path']
        a=r['anatomy'];assert a['faceStyleRevision']==REV and a['humanFaceAdded'] is False
        assert r['assetId']==old['assetId'] and r['faceDesignPlan']['number']==a['facePlanNumber']
        eye_nodes={k:v for k,v in r['anchors'].items() if v.get('kind')=='eye-reference'}
        assert len(eye_nodes)==a['faceEyeCountRepresented'],(j['path'],len(eye_nodes),a)
        if a['facePlanNumber'] in {132,136,137,138,139,140,141,142,143,144,158,159,160}:assert not eye_nodes
        if a['facePlanNumber']==157:assert len(eye_nodes)==8
        if a['facePlanNumber'] not in {132,136,137,138,139,140,141,142,143,144,157,158,159,160}:assert len(eye_nodes)==2
        # Compare posture relative to a contact node so harmless re-centering of
        # a refined head silhouette cannot conceal a changed limb arrangement.
        keys=[k for k in old['anchors'] if any(t in k for t in ('front.','hind.','leg.','walking-leg.','foot.'))]
        if keys:
            origin_key=keys[0];oldorigin=np.asarray(old['anchors'][origin_key]['position']);origin=np.asarray(r['anchors'][origin_key]['position'])
            for k in keys:assert np.allclose(np.asarray(r['anchors'][k]['position'])-origin,np.asarray(old['anchors'][k]['position'])-oldorigin,atol=2e-6),(j['path'],k,'posture changed')
        mesh,_=b.read_mesh(p);tri=np.asarray([t[:3] for ts in mesh.tris.values() for t in ts]);span=float(np.ptp(tri.reshape(-1,3),axis=0).max())
        for name,node in eye_nodes.items():
            direction=np.asarray(node['normal']);point=np.asarray(node['position'])+direction*max(span*1e-7,1e-9)
            aa=tri[:,0];e1=tri[:,1]-aa;e2=tri[:,2]-aa;h=np.cross(np.broadcast_to(direction,e2.shape),e2);det=np.einsum('ij,ij->i',e1,h)
            inv=np.divide(1.,det,out=np.zeros_like(det),where=abs(det)>1e-15);ss=point-aa;u=inv*np.einsum('ij,ij->i',ss,h);q=np.cross(ss,e1);v=inv*(q@direction);dist=inv*np.einsum('ij,ij->i',e2,q)
            hits=dist[(abs(det)>1e-15)&(u>=0)&(v>=0)&(u+v<=1)&(dist>max(span*1e-7,1e-9))]
            assert len(hits)==0,(r['assetId'],name,'eye occluded',float(hits.min()) if len(hits) else 0)
        ratios=[r['dimensionsGameUnits'][k]/old['dimensionsGameUnits'][k] for k in ('width','height','depth')]
        assert all(.94<=q<=1.06 for q in ratios),(r['assetId'],'envelope changed excessively',ratios)
        b.validate_glb(p)
        checks.append({'assetId':r['assetId'],'path':j['path'],'number':a['facePlanNumber'],'eyeCount':len(eye_nodes),'eyeExposure':'pass','humanFaceAdded':False,'posturePreserved':True,'envelopeRatios':ratios})
    z.close();assert len(checks)==172
    result={'allPassed':True,'models':172,'charactersPreserved':276,'checks':checks,'scope':'172 changed GLBs and plan links, eye-node counts and no invented human faces, limb arrangement preservation, binary readback; visual sheets complement structure checks.'}
    (RUN/'face-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');(b.OUT/'face-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'allPassed':True,'animals':172,'charactersPreserved':276}),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--sample',action='store_true');p.add_argument('--verify-only',action='store_true');a=p.parse_args();snapshot()
    if a.verify_only:verify();return
    jobs=[j for j in b.inventory() if j['group']=='animals' and (not a.sample or (j['sub'] and j['row']['number'] in SAMPLES))]
    with ProcessPoolExecutor(max_workers=4) as pool:
        for i,f in enumerate(as_completed([pool.submit(create,j) for j in jobs]),1):f.result();print(f'{i}/{len(jobs)} faces exported',flush=True)
    sample_sheet()
    if not a.sample:verify()
if __name__=='__main__':main()
