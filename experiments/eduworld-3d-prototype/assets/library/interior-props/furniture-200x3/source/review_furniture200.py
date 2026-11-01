"""Independent exported-mesh checks for furniture surface anchors."""
import json
import numpy as np
from plant_geometry import read_mesh
from review_furniture_anchors import hits
from collection_io import ROOT
OUT=ROOT/'outputs/interior-props/furniture-200x3'
KINDS={'work-surface','shelf-surface','seat','lie-down','recline','display-surface','tilted-work-surface','keyboard-surface','stand-surface','care-surface','footrest'}

def winding(tris,p):
    a,b,c=np.moveaxis(tris-p,1,0);la=np.linalg.norm(a,axis=1);lb=np.linalg.norm(b,axis=1);lc=np.linalg.norm(c,axis=1)
    num=np.einsum('ij,ij->i',a,np.cross(b,c))
    den=la*lb*lc+np.einsum('ij,ij->i',a,b)*lc+np.einsum('ij,ij->i',b,c)*la+np.einsum('ij,ij->i',c,a)*lb
    return float(np.arctan2(num,den).sum()/(2*np.pi))

def review(strict=True):
    checks=[];issues=[]
    for spec in sorted(OUT.glob('*/*.asset.json')):
        r=json.loads(spec.read_text(encoding='utf-8'));m,_=read_mesh(OUT/r['glb'])
        tris=np.asarray([t[:3] for ts in m.tris.values() for t in ts],float)
        for name,a in r['anchors'].items():
            if a['kind'] not in KINDS:continue
            p=np.asarray(a['position'],float)+[0,.001,0]
            inside=abs(winding(tris,p))>.45
            down=hits(tris,p,[0,-1,0]);distance=down[0] if down else None
            ok=bool(not inside and distance is not None and distance<=.055)
            if not ok:issues.append([r['number'],r['variant'],name,'inside' if inside else 'unsupported',distance])
            checks.append({'number':r['number'],'variant':r['variant'],'anchor':name,'clearOfSolid':not inside,'downwardSupportDistance':distance,'passed':ok})
    report={'allPassed':not issues,'checkedSurfaceAnchors':len(checks),'issues':issues,'checks':checks,
        'method':'Generalized solid-angle winding against exported triangles tests solid occupancy, preserving touching/overlapping panel boundaries; downward ray tests physical support within .055 raw game units.'}
    (OUT/'furniture-anchor-review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"Surface anchors: {len(checks)} tested, {len(issues)} issues",flush=True)
    if strict:assert not issues,issues
    return report

if __name__=='__main__':review()
