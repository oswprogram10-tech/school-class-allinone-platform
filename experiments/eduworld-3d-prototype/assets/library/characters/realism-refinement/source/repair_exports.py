"""Finish an interrupted batch without needlessly re-rendering verified exports."""
import hashlib,json
from pathlib import Path
import build_refinement as b

def main():
    bad=[]
    for j in b.inventory():
        p=b.ROOT/j['path'];r=json.loads(p.with_suffix('.asset.json').read_text(encoding='utf-8'))
        if hashlib.sha256(p.read_bytes()).hexdigest()!=r['fileSHA256']:bad.append(j)
    print('Exports requiring completion:',len(bad),flush=True)
    for j in bad:print(b.create(j)['path'],flush=True)
if __name__=='__main__':main()
