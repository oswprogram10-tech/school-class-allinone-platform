"""Build one reviewable G1 v2 server-module candidate from repository-owned recipes.

No package commands, downloads, installs, production keys, release-lock changes,
or deployment are performed. Candidate releases remain unsigned and unverified.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, 'reconfigure'):stream.reconfigure(encoding='utf-8')
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from packages.contracts.checker import (MAX_ARCHIVE_BYTES, MAX_ARCHIVE_FILES,
    ModuleCheckError, compute_content_sha256, safe_relative_path, validate_v2_semantics)
from packages.contracts.native_module import PE_MACHINES, pe_machine, validate_native_module
from 서버.game_manifest import validate_manifest_dict

RECIPES = {
    'eduworld-3d': {'server':'experiments/eduworld-3d-prototype',
        'student':'experiments/eduworld-3d-prototype','dependencies':[], 'entry':'server.cjs',
        'manifest':{'schema_version':'1.0','id':'eduworld-3d','name':'EduWorld 3D',
            'version':'1.0.0','author':'생각쑥쑥','description':'교사와 학생이 함께 사용하는 3D 학습 공간','category':'창의/학습',
            'runtime':{'type':'node_builtin','entry_file':'server.cjs','min_node_version':'>=22.5.0','bundled_dependencies':True},
            'endpoints':{'student':'/student.html','teacher':'/teacher.html','studio':'/map-lab.html','health':'/api/health'},
            'transports':['http','sse'],'permissions':{'scope_required':True,'allowed_roles':['teacher','student']},
            'storage':{'persists_data':True,'data_dir':'data/','backup_supported':True}}},
    'alley8': {'server': '교사용_프로그램/alley8', 'student': '학생용_프로그램/alley8', 'dependencies': []},
    'donut': {'server': '교사용_프로그램/donut', 'student': '학생용_프로그램/donut', 'dependencies': []},
    'pico': {'server': '교사용_프로그램/pico', 'student': '학생용_프로그램/pico', 'dependencies': ['ws']},
    'edu-runner-3d': {'server': '교사용_프로그램/edu-runner-3d',
        'student': '교사용_프로그램/edu-runner-3d/frontend_build',
        'dependencies': ['express', 'socket.io', 'qrcode', '@prisma/client'],
        'extra_dependencies': ['.prisma/client'], 'three_vendor': True},
}
SHARED = ('서버/game_worker.js', '서버/game_state.js', '서버/classroom_security.js',
          'packages/server-runtime/cloud-entry.cjs', 'packages/sdk/server-state.cjs',
          'packages/server-runtime/sqlite-checkpoint.cjs')
RUNTIME_SUFFIXES = {'.html','.css','.js','.cjs','.mjs','.json','.svg','.png','.jpg','.jpeg',
    '.gif','.webp','.glb','.gltf','.mp3','.wav','.ogg','.woff','.woff2','.ttf','.sql','.prisma','.wasm','.node'}
CLIENT_SUFFIXES = RUNTIME_SUFFIXES - {'.cjs','.sql','.prisma','.node','.wasm'}
EXCLUDED_PARTS = {'node_modules','.git','__pycache__','test','tests','src','dist','.bin','data','backups','exports','logs'}


def checked_file(root: Path, relative: str) -> Path:
    safe_relative_path(relative, 'recipe source')
    path = root / relative
    if path.is_symlink() or not path.is_file():
        raise ModuleCheckError('Source is not a regular file: '+relative)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ModuleCheckError('Source escapes repository: '+relative)
    return path


def tracked_files(root: Path, directory: str) -> list[str]:
    raw = subprocess.check_output(['git','-C',str(root),'ls-files','-z','--',directory])
    return sorted(x.decode('utf-8') for x in raw.split(b'\0') if x)


def allowed_runtime_file(relative: str, *, dependency=False) -> bool:
    path = Path(relative)
    if any(part in ('.git','__pycache__','.bin','test','tests','backups','exports','logs') for part in path.parts):
        return False
    if not dependency and any(part in ('node_modules','src','dist') for part in path.parts):
        return False
    if path.name.startswith('.') or path.name in ('package.sig','manifest.json'):
        return False
    # Only the tracked, project-owned Alley seed may be copied from a data directory.
    if 'data' in path.parts and not relative.endswith('alley8/data/default_quizzes.json'):
        return False
    return path.suffix.lower() in RUNTIME_SUFFIXES or path.name.upper().startswith(('LICENSE','LICENCE','NOTICE'))


def resolve_dependency(root: Path, owner: Path, name: str) -> Path:
    if name.startswith('/') or '..' in name.split('/') or '\\' in name:
        raise ModuleCheckError('Invalid dependency name')
    current = owner
    while current.is_relative_to(root):
        path = current / 'node_modules' / name
        if (path/'package.json').is_file():
            resolved = path.resolve()
            if not resolved.is_relative_to(root.resolve()):
                raise ModuleCheckError('Dependency is outside the repository: '+name)
            return resolved
        if current == root:
            break
        current = current.parent
    raise ModuleCheckError('Prepared dependency is missing: '+name+'; no automatic install is allowed')


def dependency_files(root: Path, owner: Path, recipe: dict) -> dict[str, bytes]:
    result = {}
    visited = set()
    pending = [(owner, name) for name in recipe['dependencies']]
    pending.extend((owner,name) for name in recipe.get('extra_dependencies',[]))
    while pending:
        from_dir, name = pending.pop()
        package = resolve_dependency(root, from_dir, name)
        if package in visited:
            continue
        visited.add(package)
        metadata = json.loads((package/'package.json').read_text(encoding='utf-8'))
        for current, dirs, names in os.walk(package, followlinks=False):
            current = Path(current)
            dirs[:] = [d for d in dirs if d not in ('node_modules','.bin','.git','test','tests','__pycache__')]
            for filename in names:
                path = current/filename
                relative = path.relative_to(root).as_posix()
                if allowed_runtime_file(relative, dependency=True):
                    result[relative] = checked_file(root, relative).read_bytes()
        pending.extend((package, name) for name in metadata.get('dependencies',{}))
        for name in metadata.get('optionalDependencies',{}):
            try:
                resolve_dependency(root, package, name)
            except ModuleCheckError:
                continue
            pending.append((package, name))
    if recipe.get('three_vendor'):
        package = resolve_dependency(root, owner, 'three')
        for path in (package/'build').glob('*.js'):
            relative = path.relative_to(root).as_posix()
            result[relative] = checked_file(root, relative).read_bytes()
        for name in ('LICENSE','package.json'):
            path=package/name
            if path.is_file():result[path.relative_to(root).as_posix()]=path.read_bytes()
    return result


def archive(files: dict[str, bytes]) -> bytes:
    if len(files)>MAX_ARCHIVE_FILES:
        raise ModuleCheckError(f'Bundle has {len(files)} files, above the existing {MAX_ARCHIVE_FILES}-file contract; dependency selection is required')
    if sum(map(len,files.values()))>MAX_ARCHIVE_BYTES:
        raise ModuleCheckError('Bundle exceeds the existing uncompressed-size contract')
    folded=set()
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as target:
        for name in sorted(files,key=lambda x:x.encode('utf-8')):
            safe_relative_path(name,'bundle path')
            if name.casefold() in folded:raise ModuleCheckError('Case-colliding bundle path: '+name)
            folded.add(name.casefold())
            info=zipfile.ZipInfo(name,(2026,11,2,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            info.external_attr=0o100644<<16
            target.writestr(info,files[name])
    return output.getvalue()


def cloud_source(game_id: str, version: str, root: Path, recipe: dict, server: dict, inner: dict, runner_linux_client=None):
    # Never copy a Windows-native Prisma library into a Linux image.
    if game_id == 'edu-runner-3d' and runner_linux_client is None:
        return None, {'valid': False, 'blocked_reason': 'A reviewed Linux Prisma engine recipe is required; Windows native libraries are not portable'}
    from cloud.server_game_package import inspect_server_package
    files={name:value for name,value in server.items() if 'node_modules' not in Path(name).parts and name!='manifest.json'}
    files['cloud-entry.js']=("'use strict';\nrequire('./packages/server-runtime/cloud-entry.cjs').start("+
        json.dumps({'gameId':game_id,'engineEntry':recipe['server']+'/'+recipe.get('entry','server.js')})+
        ").catch(error=>{console.error(error.message);process.exit(1);});\n").encode('utf-8')
    if recipe['dependencies']:
        package=json.loads(checked_file(root,recipe['server']+'/package.json').read_text(encoding='utf-8'))
        lock=json.loads(checked_file(root,recipe['server']+'/package-lock.json').read_text(encoding='utf-8'))
        package.update(name=game_id,version=version,scripts={})
        lock.update(name=game_id,version=version)
        lock['packages'][''].update(name=game_id,version=version)
    else:
        package={'name':game_id,'version':version,'dependencies':{}}
        lock={'name':game_id,'version':version,'lockfileVersion':3,'requires':True,'packages':{'':package.copy()}}
    if game_id == 'edu-runner-3d':
        generated=Path(runner_linux_client).resolve()
        if not generated.is_relative_to(root.resolve()):raise ModuleCheckError('Reviewed Linux client must be inside the workspace')
        provenance=json.loads((generated.parent/'runner-linux-client-provenance.json').read_text(encoding='utf-8'))
        expected='a2924eab1c78a0a7bb67edac5738939fa10589ef073af5542f53812a22e4a7d8'
        if (provenance.get('prisma_version')!='6.19.3' or provenance.get('binary_target')!='debian-openssl-3.0.x'
                or provenance.get('engine_sha256')!=expected):raise ModuleCheckError('Unreviewed Linux Prisma provenance')
        engine=generated/'libquery_engine-debian-openssl-3.0.x.so.node'
        if hashlib.sha256(checked_file(root,engine.relative_to(root).as_posix()).read_bytes()).hexdigest()!=expected:
            raise ModuleCheckError('Linux Prisma engine checksum changed')
        for relative,digest in provenance['files'].items():
            safe_relative_path(relative,'generated client file')
            if relative.endswith('.dll.node'):raise ModuleCheckError('Windows engine in Linux recipe')
            value=checked_file(root,(generated/relative).relative_to(root).as_posix()).read_bytes()
            if hashlib.sha256(value).hexdigest()!=digest:raise ModuleCheckError('Generated client file changed')
            if Path(relative).suffix.lower() in {'.js','.cjs','.mjs','.json','.prisma','.node','.wasm'}:
                files[recipe['server']+'/prisma-client/'+relative]=value
        # The generated client is fixed above; install only the runtime dependency graph.
        keep={'@prisma/client','express','socket.io','qrcode','three'}
        package['dependencies']={name:value for name,value in package['dependencies'].items() if name in keep}
        package.pop('devDependencies',None)
        lock['packages']['']['dependencies']=package['dependencies'].copy()
        lock['packages'][''].pop('devDependencies',None)
    files['package.json']=(json.dumps(package,indent=2)+'\n').encode()
    files['package-lock.json']=(json.dumps(lock,indent=2)+'\n').encode()
    declaration={'manifest_version':'1.0','id':game_id,'name':inner['name'],'version':version,
        'author':inner['author'],'category':inner['category'],'description':'First-party isolated game runtime candidate',
        'runtime':{'type':'server','engine':'node:22','entrypoint':'node cloud-entry.js','port':8080,
                   'health_path':'/api/health','state_protocol':'thinkgrow.server-state/1'},
        'endpoints':{'student':inner['endpoints']['student'],'teacher':inner['endpoints']['teacher'] or '/', 'health':'/api/health'},
        'transports':inner['transports'],
        'permissions':{'scope_required':True,'allowed_roles':['teacher','student'],'network_egress':'none',
            'events':['started','stage_changed','question_answered','score_updated','paused','resumed','checkpoint_saved','completed','heartbeat']},
        'resources':{'cpu':'1.0','memory':'512Mi','timeout_seconds':300,'max_concurrency':80,'max_instances':1},
        'storage':{'persists_data':True,'backup_supported':True}}
    files['manifest.json']=(json.dumps(declaration,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    raw=archive(files);inspection=inspect_server_package(raw)
    if not inspection['valid']:raise ModuleCheckError('Cloud candidate rejected: '+str(inspection['reasons']))
    return raw,{key:inspection[key] for key in ('valid','package_hash','content_hash','package_bytes','file_count')}


def candidate(game_id: str, version: str, output: Path, *, root=ROOT, runner_linux_client=None) -> dict:
    root=Path(root).resolve();output=Path(output).absolute()
    if game_id not in RECIPES:raise ModuleCheckError('No reviewed server bundle recipe: '+game_id)
    if output.exists():raise FileExistsError('Existing candidate directories are never overwritten')
    recipe=RECIPES[game_id]
    original=copy.deepcopy(recipe['manifest']) if 'manifest' in recipe else json.loads(checked_file(root,recipe['server']+'/manifest.json').read_text(encoding='utf-8'))
    inner=validate_manifest_dict(original)
    inner.update(version=version)
    inner['runtime']={**inner['runtime'],'type':'node_packaged' if recipe['dependencies'] else 'node_builtin',
        'entry_file':'server-entry.js','bundled_dependencies':True,'managed_state':'thinkgrow.local-state/1'}
    validate_manifest_dict(inner)
    server={};client={}
    eduworld_files = None
    if game_id == 'eduworld-3d':
        import runpy
        # A fixed executable/catalog allowlist; models and private data stay external.
        eduworld_files = runpy.run_path(str(root / recipe['server'] / 'tools/integration_patch.py'))['RUNTIME_BASE']
    def source_files(directory):
        return [directory+'/'+name for name in eduworld_files] if eduworld_files is not None else tracked_files(root,directory)
    def selected(relative):
        return relative in {recipe['server']+'/'+name for name in eduworld_files} if eduworld_files is not None else allowed_runtime_file(relative)
    source_dirs=[recipe['server'],recipe['student']]
    for directory in dict.fromkeys(source_dirs):
        for relative in source_files(directory):
            if selected(relative):server[relative]=checked_file(root,relative).read_bytes()
    for relative in SHARED:server[relative]=checked_file(root,relative).read_bytes()
    server.update(dependency_files(root,root/recipe['server'],recipe))
    native_modules=[]
    for relative,value in sorted(server.items()):
        if Path(relative).suffix.casefold()=='.node':
            machine=pe_machine(value)
            architecture=next((name for name,code in PE_MACHINES.items() if code==machine),None)
            if architecture is None:
                raise ModuleCheckError('Unsupported Windows Node native module architecture: '+relative)
            native_modules.append({'path':relative,'sha256':hashlib.sha256(value).hexdigest(),
                'bytes':len(value),'architecture':architecture,
                'purpose':'Prisma 6.19.3 Windows SQLite query engine' if game_id=='edu-runner-3d' else 'Signed Node native dependency'})
    for native in native_modules:validate_native_module(server[native['path']],native)
    server['server-entry.js']=("'use strict';\nprocess.argv[2]="+json.dumps(game_id)+";\nrequire('./서버/game_worker.js').main().catch(error=>{console.error(error.message);process.exit(1);});\n").encode('utf-8')
    windows_inner=copy.deepcopy(inner)
    if native_modules:windows_inner['native_modules']=native_modules
    server['manifest.json']=(json.dumps(windows_inner,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    for role,directory in [('student',recipe['student']),('teacher',recipe['server'])]:
        if game_id=='edu-runner-3d':directory=recipe['student']
        prefix=directory+'/'
        for relative in source_files(directory):
            tail=relative[len(prefix):]
            if not relative.startswith(prefix) or not selected(relative):continue
            if Path(tail).suffix.lower() not in CLIENT_SUFFIXES and not Path(tail).name.upper().startswith(('LICENSE','LICENCE','NOTICE','THREE_LICENSE')):continue
            if tail in ('server.js','server.cjs','package.json','package-lock.json','manifest.json') or 'data' in Path(tail).parts:continue
            client[role+'/'+tail]=checked_file(root,relative).read_bytes()
    entry=next((name for name in (('student/student.html',) if game_id=='eduworld-3d' else ('student/index.html','student/student.html')) if name in client),None)
    if entry is None:raise ModuleCheckError('A client entry is missing')
    teacher=next((name for name in ('teacher/index.html','teacher/dashboard.html','teacher/teacher.html') if name in client),None)
    server_zip=archive(server);client_zip=archive(client)
    cloud_zip,cloud_report=cloud_source(game_id,version,root,recipe,server,inner,runner_linux_client)
    manifest=copy.deepcopy(json.loads((ROOT/'packages/contracts/examples/game-module-v2.example.json').read_text(encoding='utf-8')))
    manifest['identity'].update(publisher_id='thinkgrow',game_id=game_id,version=version,
        release_id=f'thinkgrow/{game_id}@{version}',signing_key_id='unsigned-g4-candidate')
    manifest['compatibility']['runtimes']=[{'type':'node','version':'>=22.5.0'},{'type':'webview','version':'>=120'}]
    manifest['compatibility']['platforms']=[{'os':'windows','architecture':'x64','minimum_os':'10.0','webview':'>=120'}]
    for name in manifest['modes']:
        manifest['modes'][name]={'availability':'unverified','verification':'not_run','reason':'Unsigned development candidate; package, device, asset-rights and host acceptance remain pending'}
    def artifact(name,data):return {'path':'artifacts/'+name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
    windows_artifact={'kind':'signed_windows_bundle',**artifact('windows-server.zip',server_zip)}
    if native_modules:windows_artifact['native_modules']=native_modules
    manifest['artifacts']={'client':{'kind':'static_zip',**artifact('client.zip',client_zip)},'cloud_server':None,'windows_local_server':windows_artifact}
    manifest['entrypoints']={'student':entry,'teacher':teacher,'static':None,'server':'server-entry.js','server_health':'api/health'}
    manifest['capabilities'].update(checkpoint='read_write',events=[],network_origins=[],files=[])
    manifest['rights'].update(code_license='LicenseRef-ReviewPending',asset_licenses=[],age_rating='unknown',personal_data='pseudonymous')
    # Validate structure before creating any output directory. Artifact checks follow writes.
    validate_v2_semantics(manifest)
    output.mkdir(parents=True)
    (output/'artifacts').mkdir()
    (output/'artifacts/windows-server.zip').write_bytes(server_zip)
    (output/'artifacts/client.zip').write_bytes(client_zip)
    if cloud_zip is not None:(output/'artifacts/cloud-source.zip').write_bytes(cloud_zip)
    report={'game_id':game_id,'version':version,'unsigned_candidate':True,'production_trusted':False,
        'server_file_count':len(server),'server_unpacked_bytes':sum(map(len,server.values())),
        'client_file_count':len(client),'client_unpacked_bytes':sum(map(len,client.values())),
        'cloud_source':cloud_report,'native_modules':native_modules,
        'server_files':{name:hashlib.sha256(value).hexdigest() for name,value in sorted(server.items())},
        'pending':['Production signature and immutable release-lock review','Per-game cloud image build and verification','Complete asset-license and browser/offline dependency review','Native application host installation acceptance']}
    (output/'build-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    manifest['identity']['content_sha256']=compute_content_sha256(output)
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    validate_v2_semantics(manifest,output)
    return {'game_id':game_id,'version':version,'output':str(output),'server_files':len(server),
        'server_zip_bytes':len(server_zip),'content_sha256':manifest['identity']['content_sha256'],'production_trusted':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game_id',choices=sorted(RECIPES))
    parser.add_argument('--version',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--runner-linux-client',type=Path,help='Previously generated, checksum-reviewed Linux client; no downloads or generation here')
    args=parser.parse_args()
    try:print(json.dumps(candidate(args.game_id,args.version,args.output,runner_linux_client=args.runner_linux_client),ensure_ascii=False));return 0
    except (OSError,ValueError,subprocess.CalledProcessError) as error:
        print(str(error),file=sys.stderr);return 1

if __name__=='__main__':raise SystemExit(main())
