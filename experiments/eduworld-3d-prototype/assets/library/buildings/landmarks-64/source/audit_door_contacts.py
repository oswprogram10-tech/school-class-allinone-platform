"""Check portal overlap against the actual pre-edit GLB, not the source bounds."""
import json,zipfile
import numpy as np
from publish_doors import read_glb
from refine_doors import OUT,RUN,raw,hit_z

def intersections(tris,x,y):
    a=tris[:,0];u=tris[:,1]-a;v=tris[:,2]-a;det=u[:,0]*v[:,1]-u[:,1]*v[:,0];ok=np.abs(det)>1e-10;a=a[ok];u=u[ok];v=v[ok];det=det[ok]
    qx=x-a[:,0];qy=y-a[:,1];s=(qx*v[:,1]-qy*v[:,0])/det;t=(u[:,0]*qy-u[:,1]*qx)/det;ok=(s>=-2e-5)&(t>=-2e-5)&(s+t<=1+2e-5)
    return(a[:,2]+s*u[:,2]+t*v[:,2])[ok]

def main():
    rows=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))['assets'];baseline=json.loads((RUN/'baseline.json').read_text(encoding='utf-8'));oldrows={r['candidateId']:r for r in baseline['landmarkRows']};results=[];maxerror=0;visibilitySamples=0
    with zipfile.ZipFile(RUN/'before-landmarks64.zip')as archive:
        for row in rows:
            if not row.get('entryDesign'):continue
            cid=row['candidateId'];e=row['entryDesign'];proof=e['bodyProof'];assert proof['unchangedSourceBodyTriangles']==proof['matchedOriginalBodyTriangles']
            original=read_glb(archive.read(row['glb']));tris=np.asarray([t[:3]for ts in original.mesh.tris.values()for t in ts]);lo=np.asarray(e['portalBounds']['min']);hi=np.asarray(e['portalBounds']['max']);errors=[]
            for q in map(np.asarray,e['bodyContacts']):
                assert np.all(q>=lo-1e-6)and np.all(q<=hi+1e-6),(cid,'body point outside solid attached portal')
                before=q+np.asarray(proof['sourceToCurrentOffset'])-proof['sourceToPreviousOffset'];zs=intersections(tris,before[0],before[1]);assert len(zs),(cid,'no original body triangle under contact')
                error=float(np.min(np.abs(zs-before[2])));assert error<.0003,(cid,'contact misses exported original mesh',error);errors.append(error);maxerror=max(maxerror,error)
            assert abs(row['dimensionsGameUnits']['height']-oldrows[cid]['dimensionsGameUnits']['height'])<.0002,(cid,'upper body silhouette changed')
            source,_,_=raw(cid,row['phase']);sourceTris=np.asarray([t[:3]for ts in source.mesh.tris.values()for t in ts]);off=np.asarray(proof['sourceToCurrentOffset']);cx=e['doorCentre'][0]+off[0];front=e['doorCentre'][2]+off[2]
            for x in np.linspace(cx-e['leafWidth']*.43,cx+e['leafWidth']*.43,7):
                for y in np.linspace(.30,.18+e['leafHeight']-.10,7):
                    z=hit_z(sourceTris,float(x),float(y));assert z is None or z<=front+.02,(cid,'source architecture blocks door leaf',x,y,z,front);visibilitySamples+=1
            results.append({'candidateId':cid,'contacts':len(errors),'maxError':max(errors),'unchangedBodyTriangles':proof['matchedOriginalBodyTriangles'],'style':e['styleId']})
    assert len(results)==51 and len({x['style']for x in results})==51
    result={'allPassed':True,'models':51,'individualStyleIDs':51,'contacts':sum(x['contacts']for x in results),'unblockedDoorFaceSamples':visibilitySamples,'unchangedBodyTriangles':sum(x['unchangedBodyTriangles']for x in results),'maxExportedContactError':maxerror,'method':'each actual old-GLB surface contact lies inside the new solid portal volume; source body triangles also matched original exported geometry exactly; 7x7 door-face rays are not blocked by original body','checks':results}
    (RUN/'contact-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in result.items()if k!='checks'},ensure_ascii=False))

if __name__=='__main__':main()
