"""Verify placement anchors against exported triangles, independently of recipes."""
import json
from pathlib import Path
import numpy as np
from plant_geometry import read_mesh
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/interior-props/furniture-expansion-48'

def hits(tris,origin,direction):
    d=np.array(direction,float);o=np.array(origin,float);e1=tris[:,1]-tris[:,0];e2=tris[:,2]-tris[:,0]
    h=np.cross(d,e2);det=np.sum(e1*h,axis=1);valid=abs(det)>1e-10;inv=np.zeros_like(det);inv[valid]=1/det[valid]
    s=o-tris[:,0];u=np.sum(s*h,axis=1)*inv;q=np.cross(s,e1);v=q@d*inv;t=np.sum(e2*q,axis=1)*inv
    ok=valid&(u>=-1e-8)&(v>=-1e-8)&(u+v<=1+1e-8)&(t>1e-6)
    ts=sorted(t[ok]);return [x for i,x in enumerate(ts) if i==0 or x-ts[i-1]>1e-6]

def review():
    checks=[];issues=[]
    for path in sorted(OUT.glob('*/*.asset.json')):
        row=json.loads(path.read_text(encoding='utf-8'));mesh,_=read_mesh(OUT/row['glb'])
        triangles=np.array([t[:3] for ts in mesh.tris.values() for t in ts],float)
        for name,a in row['anchors'].items():
            kind=a['kind']
            if kind not in('work-surface','shelf-surface','seat','lie-down','recline','display-surface','tilted-work-surface'):continue
            point=np.array(a['position'],float)+[0,.001,0]
            inside=len(hits(triangles,point,[.923,.331,.197]))%2==1
            down=hits(triangles,point,[0,-1,0]);support=down[0] if down else None
            if inside or support is None or support>.055:issues.append([row['number'],row['variant'],name,'inside' if inside else 'unsupported',support])
            if row['slug']=='chair' and kind=='seat':assert .35<=point[1]<=.46
            if row['slug'] in('desk','workbench') and kind in('work-surface','tilted-work-surface'):assert .64<=point[1]<=.87
            checks.append({'number':row['number'],'variant':row['variant'],'anchor':name,'clearOfSolid':not inside,'downwardSupportDistance':support})
    report={'allPassed':not issues,'checkedSurfaceAnchors':len(checks),'checks':checks,'issues':issues,
        'method':'ray intersections against exported GLB triangles: free space at reference point and physical supporting surface within .055 game units; seated/work heights checked by role'}
    (OUT/'furniture-anchor-review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    assert not issues,issues
    print(f"FURNITURE ANCHORS PASS: {len(checks)} surface/seat/shelf references",flush=True)
    return report

if __name__=='__main__':review()
