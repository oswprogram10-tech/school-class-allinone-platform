"""Immutable conversion jobs. API processes never execute teacher-supplied code.

Static packages convert directly. Source builds and managed hosting are performed
by the separate restricted worker. Results stay outside the marketplace until
previewed and approved by a different teacher. Hosted previews have public URLs.
"""
import base64
import hashlib
import html
from html.parser import HTMLParser
import http.client
import io
import ipaddress
import json
from pathlib import PurePosixPath
import re
import socket
import ssl
import stat
import uuid
import zipfile
from urllib.parse import urljoin, urlsplit, urlunsplit, quote
from .identity import IdentityError

LIMIT = 32 * 1024 * 1024
MAX_FILES = 512
MAX_EXPANDED = 64 * 1024 * 1024
ASSETS = {'.html','.htm','.js','.mjs','.css','.json','.svg','.png','.jpg','.jpeg','.webp','.gif','.ico',
          '.wav','.mp3','.mp4','.ogg','.webm','.woff','.woff2','.ttf','.wasm','.txt','.map'}
SECRET_PATTERN=re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}|gh[pousr]_[A-Za-z0-9]{30,}')


def fail(message, code="CONVERSION_INVALID", status=400):
    raise IdentityError(message, status, code)


def public_url(value):
    try:
        u = urlsplit(value)
        if (u.scheme != 'https' or not u.hostname or u.username or u.password or u.fragment
                or u.port not in (None, 443) or not value.isascii() or re.search(r'[\s\\]',value)):
            raise ValueError()
        addresses = {row[4][0] for row in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(a).is_global for a in addresses):
            raise ValueError()
        return u, sorted(addresses)[0]
    except (ValueError, OSError):
        fail("공개 HTTPS 주소만 사용할 수 있습니다. 내부망·로그인 정보가 있는 주소는 사용할 수 없습니다.", "SOURCE_URL_REJECTED")


def fetch(value):
    """Resolve each redirect, pin the public IP, retain TLS hostname verification."""
    for _ in range(6):
        u, address = public_url(value)
        context = ssl.create_default_context()
        connection = http.client.HTTPSConnection(u.hostname, timeout=20, context=context)
        # Connecting by validated address prevents DNS rebinding. TLS still uses
        # the original hostname for certificate checks and SNI.
        def connect():
            raw = socket.create_connection((address,443), timeout=20)
            try:
                connection.sock = context.wrap_socket(raw, server_hostname=u.hostname)
            except Exception:
                raw.close()
                raise
        connection.connect = connect
        try:
            connection.request('GET',urlunsplit(('', '', u.path or '/', u.query, '')),
                               headers={'User-Agent':'ThinkGrow-Converter/1','Accept-Encoding':'identity'})
            response=connection.getresponse()
            if response.status in {301,302,303,307,308}:
                value=urljoin(value,response.getheader('Location',''))
                continue
            if response.status != 200:
                fail("원본을 가져오지 못했습니다. 공개 접근 가능한 주소인지 확인해 주세요.","SOURCE_FETCH_FAILED")
            raw=response.read(LIMIT+1)
            if len(raw)>LIMIT:fail("원본이 32 MB를 초과합니다.","SOURCE_TOO_LARGE")
            return raw,value,response.getheader('Content-Type','')
        finally:
            connection.close()
    fail("주소 이동 횟수가 너무 많습니다.","SOURCE_REDIRECT_LIMIT")


def unpack(raw):
    if len(raw)>LIMIT:fail("원본 ZIP은 32 MB 이하여야 합니다.")
    files={};total=0
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if len(z.infolist())>MAX_FILES:fail("ZIP의 파일은 512개 이하여야 합니다. node_modules는 제외해 주세요.")
            for info in z.infolist():
                if info.is_dir():continue
                name=info.filename
                parts=PurePosixPath(name).parts
                if (not parts or name.startswith('/') or '\\' in name or ':' in name
                        or any(p in {'..','.',''} for p in name.split('/')) or name in files
                        or stat.S_ISLNK(info.external_attr>>16) or info.flag_bits&1):
                    fail("ZIP에 안전하지 않은 경로나 링크가 있습니다.")
                total+=info.file_size
                if info.file_size>16*1024*1024 or total>MAX_EXPANDED:fail("압축 해제 크기가 허용 범위를 넘었습니다.")
                if any(p.lower() in {'node_modules','.git','.env','.npmrc','pip.conf','pip.ini'} or p.lower().startswith('.env.') for p in parts):
                    fail("node_modules·Git 기록·환경 비밀 파일을 제거한 뒤 다시 올려 주세요.")
                with z.open(info) as source:data=source.read(16*1024*1024+1)
                if len(data)>16*1024*1024:fail("ZIP 파일 크기를 확인해 주세요.")
                if SECRET_PATTERN.search(data):fail('원본에서 비밀 키로 보이는 값이 발견됐습니다. 키를 제거하고 교체한 뒤 다시 요청해 주세요.','SOURCE_SECRET_DETECTED')
                files[name]=data
    except (zipfile.BadZipFile, RuntimeError):fail("읽을 수 없는 ZIP 파일입니다.")
    if not files:fail("ZIP 파일이 비어 있습니다.")
    # Git archives and exported folders normally contain one enclosing directory.
    while all('/' in name for name in files) and len({n.split('/')[0] for n in files})==1:
        files={n.split('/',1)[1]:v for n,v in files.items()}
    return files


class References(HTMLParser):
    def __init__(self):super().__init__();self.paths=[]
    def handle_starttag(self,tag,attrs):
        for key,value in attrs:
            if value and (key in {'src','poster'} or (key=='href' and tag=='link')):self.paths.append(value)


def copy_site(address):
    first,final,mime=fetch(address)
    if 'text/html' not in mime:fail("정적 복사에는 HTML 페이지 주소가 필요합니다.")
    root=urlsplit(final); origin=f'https://{root.netloc}'
    initial=root.path or '/index.html'
    mapping={final:'index.html'};queue=[(final,first)];files={}
    total_bytes=len(first)
    if len(first)>16*1024*1024:fail('정적 복사 파일 크기를 초과했습니다.')
    while queue:
        url,data=queue.pop(0);name=mapping[url]
        if len(files)>=MAX_FILES or sum(map(len,files.values()))+len(data)>MAX_EXPANDED:fail("웹 복사 범위를 초과했습니다.")
        files[name]=data
        if PurePosixPath(name).suffix.lower() not in {'.html','.js','.mjs','.css'}:continue
        text=data.decode('utf-8','strict');refs=[]
        if name.endswith('.html'):
            parser=References();parser.feed(text);refs+=parser.paths
        refs+=re.findall(r'''(?:url\(\s*['"]?|(?:from|import)\s*['"]|import\(\s*['"])([^'"\s)]+)''',text)
        for ref in refs:
            candidate=urljoin(url,ref);p=urlsplit(candidate)
            if p.scheme!='https':continue
            candidate=urlunsplit((p.scheme,p.netloc,p.path,p.query,''))
            if candidate in mapping:continue
            target=p.path.lstrip('/')
            if p.netloc!=root.netloc:target='vendor/'+hashlib.sha256(candidate.encode()).hexdigest()[:16]+PurePosixPath(p.path).suffix
            if PurePosixPath(target).suffix.lower() not in ASSETS:continue
            if p.query:target=hashlib.sha256(candidate.encode()).hexdigest()[:12]+'/'+target
            # Count queued assets as well as completed files before fetching.
            if len(mapping)>=MAX_FILES:fail('웹 복사 파일 수를 초과했습니다.')
            body,actual,_=fetch(candidate)
            if len(body)>16*1024*1024 or total_bytes+len(body)>MAX_EXPANDED:
                fail('웹 복사 크기를 초과했습니다.')
            if target in mapping.values():fail("정적 복사 경로가 충돌합니다.")
            total_bytes+=len(body)
            mapping[candidate]=target;queue.append((candidate,body))
    # Replace only fetched references. API endpoints are never guessed/copied.
    import posixpath
    for url,name in mapping.items():
        if PurePosixPath(name).suffix.lower() not in {'.html','.js','.mjs','.css'}:continue
        text=files[name].decode('utf-8')
        def rewrite(match):
            ref=match.group(2);remote=urljoin(url,ref)
            if remote not in mapping:
                if ref.startswith('/') and not ref.startswith('//'):return match.group(1)+remote+match.group(3)
                return match.group(0)
            relative=posixpath.relpath(mapping[remote],posixpath.dirname(name) or '.')
            return match.group(1)+relative+match.group(3)
        text=re.sub(r'''(["'])([^"'\s]+)(["'])''',rewrite,text)
        files[name]=text.encode()
    return files


def package(files,title,version='1.0.0',entry='index.html',network='offline',origins=None,hosted_url=None):
    files=dict(files)
    if 'thinkgrow.app.json' in files:
        try:previous=json.loads(files['thinkgrow.app.json'])
        except ValueError:fail('기존 앱 매니페스트를 읽을 수 없습니다.')
        if not isinstance(previous,dict):fail('기존 앱 매니페스트 형식을 확인해 주세요.')
        entry=str(previous.get('entry') or entry)
        network=previous.get('network',network)
        origins=origins if origins is not None else previous.get('allowed_origins',[])
    if entry not in files:
        candidates=[n for n in files if n.lower().endswith('.html')]
        if len(candidates)==1:entry=candidates[0]
    if entry not in files:fail("실행할 HTML 파일이 없습니다.")
    for name,data in files.items():
        if SECRET_PATTERN.search(data):fail('앱 파일에 비밀 키로 보이는 값이 있습니다.','SOURCE_SECRET_DETECTED')
        if not re.fullmatch(r'[A-Za-z0-9_.~/-]{1,240}',name) or any(p in {'','..','.'} for p in name.split('/')):
            fail("앱 내부 파일 이름은 영문·숫자·하이픈·밑줄을 사용해 주세요.")
        if PurePosixPath(name).suffix.lower() not in ASSETS or data.startswith((b'MZ',b'\x7fELF')):
            fail("웹 앱에 실행 파일 또는 지원하지 않는 파일이 있습니다.")
    files.pop('thinkgrow.app.json',None)
    # Bundlers commonly emit absolute /assets/... paths. Resolve known files
    # under the per-session prefix rather than requesting the localhost root.
    import posixpath
    external=set(origins or [])
    for name,data in list(files.items()):
        if PurePosixPath(name).suffix not in {'.html','.css','.js','.mjs'}:continue
        text=data.decode('utf-8','strict')
        if re.search(r'''(?:fetch\(|axios\.[a-z]+\()\s*["']/''',text) and not hosted_url:
            fail('서버 API의 운영 주소가 필요합니다. 서버형 앱으로 빌드하거나 직접 호스팅 주소를 입력해 주세요.','SERVER_ENDPOINT_REQUIRED')
        for target in files:
            relative=posixpath.relpath(target,posixpath.dirname(name) or '.')
            if name.endswith(('.js','.mjs')):
                text=re.sub(r'''((?:from|import)\s*["']|import\(\s*["'])/'''+re.escape(target)+r'''(["'])''',lambda m:m.group(1)+('./'+relative if not relative.startswith('.') else relative)+m.group(2),text)
                relative=posixpath.relpath(target,posixpath.dirname(entry) or '.')
            text=text.replace('"/'+target+'"','"./'+relative+'"').replace("'/"+target+"'","'./"+relative+"'").replace('url(/'+target+')','url(./'+relative+')')
        for remote in re.findall(r'''(?:https|wss)://[^\s'"<>\\)]+''',text):
            parsed=urlsplit(remote)
            if parsed.hostname:external.add(parsed.scheme+'://'+parsed.netloc)
        files[name]=text.encode()
    from .offline_roles import valid_online_origin
    if not all(valid_online_origin(o) for o in external) or len(external)>10:fail('앱의 외부 연결 주소를 확인해 주세요.')
    if external:network='online'
    manifest={'schema_version':1,'name':title,'version':version,'host_api':1,'entry':entry,
              'runtime':'hosted' if hosted_url else 'static','network':network,
              'allowed_origins':sorted(external),'permissions':[],
              'files':{n:hashlib.sha256(v).hexdigest() for n,v in sorted(files.items())}}
    if hosted_url:manifest['hosted_url']=hosted_url
    files['thinkgrow.app.json']=json.dumps(manifest,ensure_ascii=False,sort_keys=True).encode()
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
    raw=out.getvalue()
    if len(raw)>LIMIT:fail("변환 결과가 32 MB를 초과합니다.")
    return raw,manifest


def localize_external(files):
    """Vendor declared remote assets, including their relative module imports."""
    import posixpath
    files=dict(files);queue=[(n,None) for n in files];mapping={}
    while queue:
        name,base=queue.pop(0)
        if PurePosixPath(name).suffix.lower() not in {'.html','.css','.js','.mjs'}:continue
        text=files[name].decode('utf-8','strict');refs=[]
        if name.endswith('.html'):
            parser=References();parser.feed(text);refs+=parser.paths
        refs+=re.findall(r'''(?:url\(\s*['"]?|(?:from|import)\s*['"]|import\(\s*['"])([^'"\s)]+)''',text)
        replacements={}
        for ref in refs:
            if ref.startswith(('data:','blob:','#')):continue
            if base:remote=urljoin(base,ref)
            elif ref.startswith('https://'):remote=ref
            elif ref.startswith('//'):remote='https:'+ref
            else:continue
            if not remote.startswith('https://'):fail('HTTPS 외부 자료만 포함할 수 있습니다.')
            if remote not in mapping:
                if len(files)>=MAX_FILES:fail('외부 자료 파일 수를 초과했습니다.')
                body,actual,mime=fetch(remote)
                suffix=PurePosixPath(urlsplit(actual).path).suffix.lower()
                if suffix not in ASSETS:
                    suffix='.js' if 'javascript' in mime else '.css' if 'text/css' in mime else ''
                if not suffix:fail('외부 자료의 파일 유형을 확인할 수 없습니다.')
                target='vendor/'+hashlib.sha256(remote.encode()).hexdigest()[:24]+suffix
                if len(body)>16*1024*1024 or sum(map(len,files.values()))+len(body)>MAX_EXPANDED:fail('외부 자료 포함 크기를 초과했습니다.')
                mapping[remote]=target;files[target]=body;queue.append((target,actual))
            replacements[ref]=posixpath.relpath(mapping[remote],posixpath.dirname(name) or '.')
        for ref,target in replacements.items():
            target='./'+target if not target.startswith('.') else target
            text=text.replace('"'+ref+'"','"'+target+'"').replace("'"+ref+"'","'"+target+"'").replace('url('+ref+')','url('+target+')')
        files[name]=text.encode()
    return files


def hosted_package(address,title):
    u,_=public_url(address)
    origin=f'https://{u.netloc}'
    page=('<!doctype html><meta charset="utf-8"><title>'+html.escape(title)+'</title>'
          '<style>html,body,iframe{margin:0;width:100%;height:100%;border:0}</style>'
          '<iframe sandbox="allow-scripts allow-same-origin allow-forms" referrerpolicy="no-referrer" src="'+html.escape(address,quote=True)+'"></iframe>')
    return package({'index.html':page.encode()},title,network='online',origins=[origin],hosted_url=address)


def analyze(files):
    # A source index.html with package.json is usually Vite source, not a build.
    has_source_package = 'package.json' in files
    if 'requirements.txt' in files:fail('이 버전의 플랫폼 빌드는 Node/Next.js를 지원합니다. Python 앱은 직접 호스팅한 웹 주소로 연결해 주세요.','UNSUPPORTED_BUILD_RUNTIME')
    for directory in ('out/','dist/','build/',''):
        if not directory and has_source_package:continue
        if directory+'index.html' in files:
            selected={n[len(directory):]:v for n,v in files.items() if n.startswith(directory) and PurePosixPath(n).suffix.lower() in ASSETS}
            return 'static',selected
    if 'package.json' in files:
        try:
            meta=json.loads(files['package.json']);deps={**meta.get('dependencies',{}),**meta.get('devDependencies',{})}
        except (ValueError,TypeError):fail("package.json을 읽을 수 없습니다.")
        return ('nextjs' if 'next' in deps else 'node'),files
    if len([n for n in files if n.lower().endswith('.html')])==1 or 'thinkgrow.app.json' in files:
        return 'static',{n:v for n,v in files.items() if PurePosixPath(n).suffix.lower() in ASSETS}
    fail("index.html 또는 package.json을 찾지 못했습니다.")


class AppConverter:
    def __init__(self,materials):self.materials=materials;self.db=materials.db
    def get(self,actor,job_id,review=False):
        who=self.materials._teacher(actor)
        if not re.fullmatch(r'[a-f0-9]{32}',job_id or ''):fail("변환 번호를 확인해 주세요.")
        snap=self.db.collection('appConversions').document(job_id).get()
        if not snap.exists:fail("변환 작업을 찾지 못했습니다.",status=404)
        job=snap.to_dict()
        if job['owner_id']!=who and not (review and job['status'] in {'ready','approved'}):fail("이 변환 작업에 접근할 수 없습니다.",status=403)
        return job
    def create(self,actor,data):
        owner=self.materials._teacher(actor);kind=data.get('kind');title=str(data.get('title') or '').strip()[:100]
        if not title or data.get('rights_confirmed') is not True:fail("앱 이름과 배포 권한 확인이 필요합니다.")
        if kind not in {'zip','git','url'}:fail("ZIP·Git·웹 주소 중에서 선택해 주세요.")
        hosting=data.get('hosting','self');mode=data.get('url_mode','copy')
        if hosting not in {'self','platform'} or mode not in {'copy','link'}:fail("호스팅·웹 주소 처리 방식을 확인해 주세요.")
        job_id=uuid.uuid4().hex;job={'id':job_id,'owner_id':owner,'title':title,'kind':kind,'hosting':hosting,'url_mode':mode,'status':'queued'}
        pending_source=None
        if kind=='zip':
            try:raw=base64.b64decode(data.get('zip_base64',''),validate=True)
            except (ValueError,TypeError):fail("ZIP 인코딩을 확인해 주세요.")
            unpack(raw) # Validate bounds and sensitive files before persisting.
            pending_source=raw
            job['source_sha256']=hashlib.sha256(raw).hexdigest()
            job['source_archive_sha256']=job['source_sha256']
        else:
            address=str(data.get('url') or '');public_url(address);job['url']=address
            if kind=='git':
                u=urlsplit(address)
                if u.netloc!='github.com' or not re.fullmatch(r'/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?',u.path) or u.query:fail("Git 입력은 공개 GitHub 저장소의 HTTPS 주소를 사용해 주세요.")
                ref=str(data.get('ref') or 'main')
                if not re.fullmatch(r'[A-Za-z0-9_./-]{1,120}',ref) or '..' in ref:fail("Git 브랜치 또는 커밋을 확인해 주세요.")
                job['ref']=ref
        hosted=str(data.get('hosted_url') or '')
        if hosted:public_url(hosted);job['hosted_url']=hosted
        from datetime import datetime,timezone
        from google.api_core.exceptions import AlreadyExists
        day=datetime.now(timezone.utc).strftime('%Y%m%d')
        for slot in range(10):
            quota=self.db.collection('appConversionQuotas').document(hashlib.sha256(owner.encode()).hexdigest()+'_'+day+'_'+str(slot))
            try:
                quota.create({'job_id':job_id});break
            except AlreadyExists:continue
        else:fail('하루 변환 요청은 교사당 10회까지 가능합니다.','CONVERSION_DAILY_LIMIT',429)
        job['created_at']=datetime.now(timezone.utc).isoformat()
        if pending_source is not None:self.materials._write_bytes('app-conversions/'+job_id+'/source.zip',pending_source)
        self.db.collection('appConversions').document(job_id).set(job)
        return job
    def convert(self,job):
        """Trusted worker entry point, never called by an HTTP request."""
        if job['kind']=='url':
            if job['url_mode']=='link':return self.finish(job,*hosted_package(job['url'],job['title']))
            files=copy_site(job['url'])
        else:
            raw=self.materials._read_bytes('app-conversions/'+job['id']+'/source.zip')
            if raw is None and job['kind']=='git':
                u=urlsplit(job['url']);repo=u.path.strip('/').removesuffix('.git')
                raw,_,_=fetch('https://github.com/'+repo+'/archive/'+quote(job['ref'],safe='')+'.zip')
            if not raw:fail("변환 원본을 찾지 못했습니다.")
            if job.get('source_archive_sha256') and hashlib.sha256(raw).hexdigest()!=job['source_archive_sha256']:fail('변환 원본의 해시가 변경됐습니다.','SOURCE_CHANGED',409)
            files=unpack(raw)
        canonical=self.source_zip(files)
        job['source_sha256']=hashlib.sha256(canonical).hexdigest()
        job['source_archive_sha256']=job['source_sha256']
        self.materials._write_bytes('app-conversions/'+job['id']+'/source.zip',canonical)
        runtime,selected=analyze(files)
        if job['hosting']=='self' and job.get('hosted_url'):
            return self.finish(job,*hosted_package(job['hosted_url'],job['title']))
        if runtime=='static':return self.finish(job,*package(localize_external(selected),job['title']))
        job.update(status='awaiting_build',framework=runtime)
        self.materials._write_bytes('app-conversions/'+job['id']+'/source.zip',self.source_zip(files))
        self.db.collection('appConversions').document(job['id']).set(job)
        return job
    def retry(self,actor,job_id,data):
        job=self.get(actor,job_id)
        if job['status']!='needs_attention':fail('확인이 필요한 작업만 다시 요청할 수 있습니다.',status=409)
        if data.get('hosted_url'):
            public_url(data['hosted_url']);job['hosted_url']=data['hosted_url'];job['hosting']='self'
        job.update(status='queued');job.pop('error_code',None);job.pop('error_message',None)
        self.db.collection('appConversions').document(job_id).set(job)
        return job
    @staticmethod
    def source_zip(files):
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
            for n,v in sorted(files.items()):
                info=zipfile.ZipInfo(n,(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
        return out.getvalue()
    def finish(self,job,raw,manifest):
        from .class_materials import verify_file_signature
        verify_file_signature(raw,'.zip','app','web_app')
        digest=hashlib.sha256(raw).hexdigest()
        existing=self.db.collection('appConversions').document(job['id']).get()
        if existing.exists and existing.to_dict().get('status') in {'ready','approved'}:
            if existing.to_dict().get('sha256')!=digest:fail('이미 확정된 변환 결과는 바꿀 수 없습니다.',status=409)
            return existing.to_dict()
        self.materials._write_bytes('app-conversions/'+job['id']+'/result.zip',raw)
        job.update(status='ready',sha256=digest,manifest=manifest)
        job['report']={'entry':manifest['entry'],'runtime':manifest['runtime'],'network':manifest['network'],
                       'file_count':len(manifest['files']),'source_sha256':job.get('source_sha256'),'artifact_sha256':digest}
        self.db.collection('appConversions').document(job['id']).set(job)
        return job
    def preview(self,actor,job_id):
        job=self.get(actor,job_id,review=True)
        if job['status'] not in {'ready','approved'}:fail("변환 결과가 아직 준비되지 않았습니다.",status=409)
        raw=self.materials._read_bytes('app-conversions/'+job_id+'/result.zip')
        if not raw or hashlib.sha256(raw).hexdigest()!=job['sha256']:fail("미리보기 원본의 무결성을 확인할 수 없습니다.",status=409)
        self.db.collection('appConversionPreviews').document(job_id+'_'+hashlib.sha256(actor['id'].encode()).hexdigest()).set({'sha256':job['sha256']})
        return {'zip_base64':base64.b64encode(raw).decode(),'preview_html':preview_document(raw),'sha256':job['sha256'],'manifest':job['manifest']}
    def approve(self,actor,job_id):
        job=self.get(actor,job_id,review=True)
        if job['owner_id']==actor['id']:fail("다른 교사의 독립 검토가 필요합니다.","SELF_REVIEW_FORBIDDEN",403)
        if job['status']=='approved':return job
        preview=self.db.collection('appConversionPreviews').document(job_id+'_'+hashlib.sha256(actor['id'].encode()).hexdigest()).get()
        if not preview.exists or preview.to_dict().get('sha256')!=job['sha256']:fail("현재 결과를 미리보기한 뒤 승인해 주세요.","PREVIEW_REQUIRED",409)
        result=self.preview(actor,job_id);raw=base64.b64decode(result['zip_base64'])
        # Reuse the material upload/review policy instead of publishing a bypass.
        from datetime import datetime,timezone
        from .class_materials import verify_file_signature
        verify_file_signature(raw,'.zip','app','web_app')
        material_id='mat_'+job_id
        from .class_materials import TEACHER_STORAGE_LIMIT
        if not self.db.collection('classMaterials').document(material_id).get().exists and self.materials._get_teacher_storage_usage(job['owner_id'])+len(raw)>TEACHER_STORAGE_LIMIT:
            fail('자료 보관 용량을 초과했습니다. 기존 자료를 정리한 뒤 다시 승인해 주세요.','STORAGE_QUOTA_EXCEEDED',409)
        material={'id':material_id,'type':'class_material','subtype':'app','app_kind':'web_app',
                  'app_meta':job['manifest'],'title':job['title'],'owner_id':job['owner_id'],
                  'version':job['manifest']['version'],'filename':'app.zip','extension':'.zip',
                  'mime_type':'application/zip','sha256':job['sha256'],'size':len(raw),
                  'review_status':'pending_review','rights_confirmed':True,
                  'created_at':datetime.now(timezone.utc).isoformat(),'tags':[],
                  'offline_available':job['manifest']['network']=='offline'}
        self.materials._write_bytes(self.materials._storage_path(material_id,material['version'],job['sha256']),raw)
        ref=self.db.collection('classMaterials').document(material_id)
        existing=ref.get()
        if existing.exists:
            if existing.to_dict().get('sha256')!=job['sha256']:fail('게시 결과가 충돌합니다.',status=409)
        else:
            # Atomic create makes repeated/concurrent approvals publish one ID.
            ref.create(material)
        self.materials.review_app(actor,material_id,True,notes='변환 결과 '+job['sha256'])
        job.update(status='approved',material_id=material_id,reviewer_id=actor['id'])
        self.db.collection('appConversions').document(job_id).set(job)
        return job


def preview_document(raw):
    """Inline local assets for an opaque-origin sandbox; never serve code on API origin."""
    import mimetypes,posixpath
    files=unpack(raw);manifest=json.loads(files['thinkgrow.app.json'])
    cache={};active=set()
    def asset(name,depth=0):
        if name in cache:return cache[name]
        if name not in files or name in active or depth>20:return 'about:blank'
        active.add(name);data=files[name];ext=PurePosixPath(name).suffix.lower()
        if ext in {'.html','.htm','.css','.js','.mjs'}:
            text=data.decode('utf-8','replace')
            # Resolve quoted local references and CSS url() relative to each file.
            def rewrite(match):
                value=match.group(2)
                if value.startswith(('data:','https:','http:','#','blob:','//')):return match.group(0)
                target=posixpath.normpath(posixpath.join(posixpath.dirname(name),value.split('?')[0])) if not value.startswith('/') else value.lstrip('/')
                if target not in files:return match.group(0)
                return match.group(1)+asset(target,depth+1)+match.group(3)
            text=re.sub(r'''(["'])([^"'\s]+)(["'])''',rewrite,text)
            data=text.encode()
        uri='data:'+(mimetypes.guess_type(name)[0] or 'application/octet-stream')+';base64,'+base64.b64encode(data).decode()
        if len(uri)>48*1024*1024:fail('미리보기 크기를 초과했습니다.')
        active.remove(name);cache[name]=uri;return uri
    entry=asset(manifest['entry']);origins=' '.join(manifest.get('allowed_origins',[]))
    policy="default-src 'none'; script-src 'unsafe-inline' data: blob:; style-src 'unsafe-inline' data:; img-src data: blob:; media-src data: blob:; font-src data:; connect-src "+(origins or "'none'")+"; frame-src data: "+origins+"; form-action 'none'; base-uri 'none'"
    return '<meta http-equiv="Content-Security-Policy" content="'+html.escape(policy,quote=True)+'"><iframe style="border:0;width:100%;height:95vh" sandbox="allow-scripts allow-forms" src="'+entry+'"></iframe>'
