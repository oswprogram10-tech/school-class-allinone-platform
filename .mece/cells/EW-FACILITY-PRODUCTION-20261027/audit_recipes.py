import sys,json,hashlib,numpy as np
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(PROJECT/'experiments/eduworld-3d-prototype/assets/library/buildings/facility-expansion-20261027/source'))
import build_facilities as b
d=json.loads((b.OUT/'production-plan.json').read_text(encoding='utf-8'));seen={};dup=[];fail=[]
for r in d['types']:
 if not r['productionState'].startswith('독립'):continue
 try:
  h=b.make(r);v=np.array([p for m in sorted(h.mesh.tris) for t in h.mesh.tris[m] for p in t[:3]],dtype='<f4').tobytes();sha=hashlib.sha256(v).hexdigest()
  if sha in seen:dup.append([r['id'],r['name'],seen[sha]])
  else:seen[sha]=[r['id'],r['name']]
 except Exception as e:fail.append([r['id'],r['name'],str(e)])
(b.RUN/'recipe-audit.json').write_text(json.dumps({'duplicates':dup,'failures':fail},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'duplicates':len(dup),'failures':fail},ensure_ascii=True))
