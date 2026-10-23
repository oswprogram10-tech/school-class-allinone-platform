"""Inspect release contents and boot transformed local server in a synthetic temporary folder."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from integration_patch import GAME, REPO, RUNTIME


def check(output,node):
    hashes=json.loads((output/'EduWorld_3D_Package_Hashes_0.4.0.json').read_text(encoding='utf-8'))
    for entry in hashes['files']:
        raw=(output/entry['name']).read_bytes();assert len(raw)==entry['bytes'] and hashlib.sha256(raw).hexdigest()==entry['sha256']
    with zipfile.ZipFile(output/'EduWorld_3D_Classroom_0.4.0.zip') as archive:
        assert archive.testzip() is None
        names=set(archive.namelist())
        assert all('eduworld-3d/'+name in names for name in RUNTIME)
        assert not any('/data/' in name or name.endswith(('.tmp','.bak','.lock')) for name in names)
    html=(output/'EduWorld_3D_Standalone_0.4.0.html').read_text(encoding='utf-8')
    assert not re.search(r'<script\b[^>]*\bsrc=',html,re.I) and '<link rel="stylesheet"' not in html
    assert 'The MIT License' in html and 'EduWorldCore' in html
    map_html=(output/'EduWorld_3D_Map_Lab_0.4.0.html').read_text(encoding='utf-8')
    assert not re.search(r'<script\b[^>]*\bsrc=',map_html,re.I) and '<link rel="stylesheet"' not in map_html
    assert 'EduMapEditor' in map_html and '20×20' in map_html
    directory=Path(tempfile.mkdtemp(prefix='eduworld-test-package-')).resolve();child=None
    try:
        module=directory/'module';module.mkdir()
        with zipfile.ZipFile(output/'EduWorld_3D_Module_UNSIGNED_0.4.0.zip') as archive:
            assert archive.testzip() is None
            for item in archive.infolist():
                target=(module/item.filename).resolve();assert target.is_relative_to(module) and not item.is_dir()
                target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(archive.read(item))
        sys.path.insert(0,str(REPO))
        manifest_module=importlib.import_module('서버.game_manifest');installer=importlib.import_module('서버.game_installer')
        manifest=manifest_module.validate_manifest_dict(json.loads((module/'manifest.json').read_text(encoding='utf-8')))
        for file in module.rglob('*'):
            if file.is_file():
                assert file.suffix in installer.ALLOWED_EXTENSIONS,file
                assert file.suffix!='.cjs'
                if file.suffix=='.js':subprocess.run([node,'--check',str(file)],check=True,capture_output=True)
                if file.suffix=='.html':
                    for source in re.findall(r'(?:src|href)="([^"#?]+)"',file.read_text(encoding='utf-8')):
                        if source.startswith(('https:','http:')) or source in ('./',):continue
                        if source.endswith(('.js','.css','.html')):assert (file.parent/source).resolve().is_file(),source
        try:manifest_module.validate_module_files(module,manifest,trusted_keys={})
        except manifest_module.ManifestSecurityError as error:
            assert '서명' in str(error)
        else:raise AssertionError('Unsigned module must be rejected')
        with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        env=dict(os.environ,PORT=str(port),EDUWORLD_DATA_DIR=str(directory/'synthetic-data'))
        for name in ['CLASSROOM_GAME_SCOPE','CLASSROOM_GAME_PORT','CLASSROOM_AUTH_SECRET','CLASSROOM_INSTANCE_TOKEN','THINKGROW_CLOUD_RUNTIME','EDUWORLD_HOST','EDUWORLD_TLS_CERT','EDUWORLD_TLS_KEY']:env.pop(name,None)
        child=subprocess.Popen([node,str(module/'server.js')],cwd=module,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        for _ in range(100):
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/health',timeout=.3) as response:health=json.load(response)
                assert health['version']=='0.4.0';break
            except OSError:
                if child.poll() is not None:raise AssertionError(child.stderr.read().decode())
                time.sleep(.05)
        else:raise AssertionError('Packaged server did not start')
        for source in RUNTIME:
            if source.endswith('.cjs') or source.endswith('.txt'):continue
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/'+source,timeout=2) as response:assert response.status==200
        report={'version':'0.4.0','hashesVerified':True,'classroomZipFiles':len(names),'moduleFiles':len(list(module.rglob('*'))),'runtimeFiles':len(RUNTIME),'staticReferencesComplete':True,'transformedJavaScriptSyntax':True,'packagedServerHealth':health,'unsignedInstallCorrectlyRejected':True,'standaloneFullyEmbedded':True,'terrainLabFullyEmbedded':True,'standaloneDirectBrowserOpenVerified':False,'existingAppModified':False}
        (output/'EduWorld_3D_Package_Verification_0.4.0.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False))
    finally:
        if child:
            child.terminate()
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)
        assert directory.parent==Path(tempfile.gettempdir()).resolve() and directory.name.startswith('eduworld-test-package-')
        shutil.rmtree(directory)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);parser.add_argument('--node',default=shutil.which('node'));args=parser.parse_args()
    if not args.node:raise SystemExit('Node.js is required')
    check(args.output.resolve(),args.node)
