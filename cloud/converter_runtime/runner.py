"""One fresh Cloud Run Job execution per source build, with an IAM-empty SA.

The root parent owns artifact-transfer URLs. Teacher scripts run as UID 10001,
receive no credentials/transfer URLs, and cannot change the parent or recipe.
"""
import io,json,os,pathlib,resource,shutil,signal,stat,subprocess,tempfile,urllib.request,zipfile

MAX_SOURCE=32*1024*1024
MAX_RESULT=512*1024*1024


def script(command,workspace):
    def restrict():
        resource.setrlimit(resource.RLIMIT_NPROC,(128,128))
        resource.setrlimit(resource.RLIMIT_NOFILE,(1024,1024))
        resource.setrlimit(resource.RLIMIT_FSIZE,(512*1024*1024,512*1024*1024))
        os.setgroups([]);os.setgid(10001);os.setuid(10001)
    process=subprocess.Popen(command,cwd=workspace,env={'PATH':os.environ['PATH'],'HOME':'/tmp/build-home',
        'CI':'1','NEXT_TELEMETRY_DISABLED':'1','NODE_OPTIONS':'--max-old-space-size=1536',
        'RAYON_NUM_THREADS':'2','UV_THREADPOOL_SIZE':'4'},
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        start_new_session=True,preexec_fn=restrict)
    try:
        if process.wait(timeout=600)!=0:raise ValueError('BUILD_COMMAND_FAILED')
    finally:
        try:os.killpg(process.pid,signal.SIGKILL)
        except ProcessLookupError:pass


def stop_build_processes():
    # npm scripts may detach into another process group. No code from the build
    # may race the privileged result collector.
    for _ in range(10):
        found=False
        for proc in pathlib.Path('/proc').iterdir():
            if not proc.name.isdigit():continue
            try:
                status=(proc/'status').read_text()
                if 'State:\tZ' in status:continue
                uid=next(line for line in status.splitlines() if line.startswith('Uid:')).split()[1]
                if uid=='10001':os.kill(int(proc.name),signal.SIGKILL);found=True
            except (OSError,StopIteration):pass
        if not found:return
    raise ValueError('BUILD_PROCESS_DID_NOT_STOP')


def run():
    source_url=os.environ.pop('SOURCE_URL');result_url=os.environ.pop('RESULT_URL')
    try:
        with urllib.request.urlopen(source_url,timeout=30) as response:raw=response.read(MAX_SOURCE+1)
        if len(raw)>MAX_SOURCE:raise ValueError('SOURCE_TOO_LARGE')
        with tempfile.TemporaryDirectory(prefix='tg-source-') as directory:
            workspace=pathlib.Path(directory);os.chown(workspace,10001,10001)
            home=pathlib.Path('/tmp/build-home');home.mkdir(exist_ok=True);os.chown(home,10001,10001)
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if len(z.infolist())>512 or sum(i.file_size for i in z.infolist())>64*1024*1024:raise ValueError('SOURCE_LIMIT')
                for info in z.infolist():
                    parts=pathlib.PurePosixPath(info.filename).parts
                    if not parts or info.filename.startswith('/') or any(p in {'.','..'} for p in parts) or '\\' in info.filename or ':' in info.filename or stat.S_ISLNK(info.external_attr>>16):raise ValueError('SOURCE_PATH')
                    path=workspace.joinpath(*parts)
                    if info.is_dir():path.mkdir(parents=True,exist_ok=True)
                    else:path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(z.read(info))
            for path in workspace.rglob('*'):os.chown(path,10001,10001)
            if not (workspace/'package-lock.json').is_file():raise ValueError('LOCKFILE_REQUIRED')
            meta=json.loads((workspace/'package.json').read_text())
            is_next='next' in {**meta.get('dependencies',{}),**meta.get('devDependencies',{})}
            if is_next:
                configs=[workspace/n for n in ['next.config.js','next.config.mjs','next.config.ts'] if (workspace/n).is_file()]
                if len(configs)>1:raise ValueError('MULTIPLE_NEXT_CONFIGS')
                imported='const original={};\n'
                if configs:
                    original=configs[0];saved=workspace/('__thinkgrow_original_next_config'+original.suffix)
                    original.rename(saved)
                    imported="import original from './"+saved.name+"';\n"
                # Config code still executes only inside the UID-10001 build.
                # Explicit static exports remain static; server apps use the
                # official traced standalone output, keeping the 64 MB cap.
                (workspace/'next.config.mjs').write_text(imported+"export default async (...args)=>{const config=typeof original==='function'?await original(...args):await original;return {...config,output:config.output==='export'?'export':'standalone',distDir:'.next',experimental:{...config.experimental,cpus:2}};};\n")
            script(['npm','ci','--ignore-scripts','--no-audit','--no-fund'],workspace)
            script(['npm','run','build'],workspace)
            stop_build_processes()
            root=next((workspace/n for n in ['out','dist','build'] if (workspace/n/'index.html').is_file()),workspace)
            kind='server' if root==workspace else 'static'
            if is_next and kind=='server':
                standalone=workspace/'.next/standalone'
                if not (standalone/'server.js').is_file():raise ValueError('NEXT_STANDALONE_OUTPUT_MISSING')
                for source,destination in [(workspace/'public',standalone/'public'),(workspace/'.next/static',standalone/'.next/static')]:
                    if source.is_dir():shutil.copytree(source,destination,dirs_exist_ok=True,symlinks=True)
                metadata=standalone/'package.json'
                runtime=json.loads(metadata.read_text()) if metadata.is_file() else {}
                runtime['scripts']={**runtime.get('scripts',{}),'start':'node server.js'}
                metadata.write_text(json.dumps(runtime))
                root=standalone
            target=io.BytesIO();total=0;count=0
            with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
                z.writestr('_thinkgrow_result.json',json.dumps({'kind':kind}))
                for path in root.rglob('*'):
                    if path.name=='_thinkgrow_result.json':raise ValueError('RESERVED_OUTPUT_NAME')
                    if path.is_symlink():
                        if kind!='server' or not path.resolve().is_relative_to(root):raise ValueError('BUILD_SYMLINK')
                        item=zipfile.ZipInfo(path.relative_to(root).as_posix());item.create_system=3;item.external_attr=0o120777<<16
                        z.writestr(item,os.readlink(path));continue
                    if not path.is_file():continue
                    name=path.relative_to(root).as_posix()
                    if name.startswith(('.git/','.next/cache/')):continue
                    if path.name=='.env' or path.name.startswith('.env.'):raise ValueError('BUILD_SECRET_FILE')
                    size=path.stat().st_size;count+=1;total+=size
                    if size>64*1024*1024 or total>MAX_RESULT or count>100000:raise ValueError('RESULT_TOO_LARGE')
                    z.write(path,name)
            result=target.getvalue()
            if len(result)>MAX_RESULT:raise ValueError('RESULT_TOO_LARGE')
    except Exception as error:
        target=io.BytesIO()
        with zipfile.ZipFile(target,'w') as z:z.writestr('_thinkgrow_result.json',json.dumps({'kind':'error','code':str(error) if isinstance(error,ValueError) else 'BUILD_FAILED'}))
        result=target.getvalue()
    request=urllib.request.Request(result_url,data=result,method='PUT',headers={'Content-Type':'application/zip'})
    with urllib.request.urlopen(request,timeout=120) as response:
        if response.status not in {200,201}:raise RuntimeError('RESULT_UPLOAD_FAILED')

if __name__=='__main__':run()
