"""Verify runtime packaging with representative exterior models and all interior templates."""
import argparse,json,sys
from pathlib import Path
import integration_patch as registration
import package as packaging
import check_release

def main(output,node):
    # Do not rebuild the thousands of unrelated library models just to verify
    # new module inclusion. No production manifest or source file is modified.
    import subprocess
    root=Path(__file__).resolve().parents[1]
    raw=subprocess.check_output([node,'-e',"const S=require('./src/spaces.js'),A=require('./src/assets.js');process.stdout.write(JSON.stringify([...new Set([...Object.values(S.PROFILES).map(p=>p.glb),...A.list().filter(x=>x.id.startsWith('glb:')&&x.glb).map(x=>x.glb.url)])]))"],cwd=root)
    models=json.loads(raw)
    runtime=list(registration.RUNTIME_BASE)+models
    assert {'server/spaces.cjs','src/spaces.js','src/interior-view.js','src/entry-controls.js','src/entry-editor.js'}<=set(runtime)
    packaging.RUNTIME=runtime
    check_release.RUNTIME=runtime
    packaging.build(output)
    check_release.check(output,node)
    summary={'scope':'isolated packaging fixture: full runtime + representative exteriors and all shared interiors','runtimeFiles':len(runtime),'models':models,'allLibraryPackaged':False,'deployed':False}
    (output/'entry-package-scope.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);p.add_argument('--node',required=True);args=p.parse_args();main(args.output.resolve(),args.node)
