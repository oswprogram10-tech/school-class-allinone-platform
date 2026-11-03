"""Credential-free source builds; trusted image packaging and dedicated runtimes."""
from datetime import timedelta
import hashlib
import io
import json
import os
import posixpath
import re
import tarfile
import time
import zipfile
import google.auth
from google.auth.transport.requests import AuthorizedSession, Request
from google.cloud import storage
from .app_converter import fail, package, hosted_package, unpack, localize_external


class CloudBuilder:
    def __init__(self):
        self.project=os.environ['GCLOUD_PROJECT'];self.region=os.environ.get('THINKGROW_CONVERTER_REGION','us-central1')
        self.bucket_name=os.environ['THINKGROW_CONVERTER_BUCKET']
        self.operator=os.environ['THINKGROW_CONVERTER_OPERATOR_SA']
        self.runtime=os.environ['THINKGROW_CONVERTER_RUNTIME_SA']
        self.credentials,_=google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
        self.http=AuthorizedSession(self.credentials)
        self.bucket=storage.Client(project=self.project,credentials=self.credentials).bucket(self.bucket_name)
    def request(self,host,path,method='GET',payload=None,allow_status=()):
        if host not in {'run.googleapis.com','cloudbuild.googleapis.com'}:raise ValueError('host')
        response=self.http.request(method,'https://'+host+path,json=payload,timeout=60,allow_redirects=False)
        if response.status_code in allow_status:return {'_http_status':response.status_code}
        if response.status_code>=300:
            # Operator diagnostics must never include signed URLs or request bodies.
            try:error=response.json().get('error',{})
            except ValueError:error={}
            message=re.sub(r'https?://[^\s]+','[URL]',str(error.get('message','')))[:800]
            print(json.dumps({'converter_cloud_error':response.status_code,'host':host,'method':method,
                              'path':path.split('?')[0],'status':error.get('status'),'message':message}),flush=True)
            fail('클라우드 빌드·호스팅 작업을 완료하지 못했습니다.','CONVERTER_CLOUD_ERROR',502)
        return response.json() if response.content else {}
    def wait(self,host,operation,version='v2',timeout=1500):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            result=self.request(host,'/'+version+'/'+operation['name'])
            if result.get('done'):
                if result.get('error'):fail('빌드·배포 작업이 실패했습니다.','CONVERTER_OPERATION_FAILED',502)
                return result.get('response',{})
            time.sleep(3)
        fail('빌드·배포 결과 확인 시간이 초과됐습니다.','CONVERTER_OPERATION_TIMEOUT',504)
    def signed(self,blob,method):
        self.credentials.refresh(Request())
        return blob.generate_signed_url(version='v4',expiration=timedelta(minutes=30),method=method,
            service_account_email=self.operator,access_token=self.credentials.token,
            **({'content_type':'application/zip','query_parameters':{'ifGenerationMatch':'0'}} if method=='PUT' else {}))
    def wait_build(self,operation,timeout=900):
        # Regional create may return the legacy operations/build/... name, which
        # is not a regional operations resource. Poll its typed Build metadata.
        identifier=operation.get('metadata',{}).get('build',{}).get('id','')
        if not re.fullmatch(r'[a-f0-9-]{36}',identifier):fail('빌드 식별자를 확인하지 못했습니다.','BUILD_ID_MISSING',502)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            result=self.request('cloudbuild.googleapis.com',f'/v1/projects/{self.project}/locations/{self.region}/builds/{identifier}')
            status=result.get('status')
            if status=='SUCCESS':return result
            if status not in {'STATUS_UNKNOWN','PENDING','QUEUED','WORKING'}:
                fail('이미지 포장 작업이 실패했습니다.','CONVERTER_OPERATION_FAILED',502)
            time.sleep(3)
        fail('이미지 포장 결과 확인 시간이 초과됐습니다.','CONVERTER_OPERATION_TIMEOUT',504)
    def hosting_slot(self,converter,job):
        from google.cloud import firestore
        slots=os.environ.get('THINKGROW_CONVERTER_HOST_SLOTS','').split(',')
        if not slots or any(not re.fullmatch(r'tg-app-slot-[0-9]{2,4}',name) for name in slots):
            fail('전용 실행 공간 설정이 필요합니다.','HOSTING_SLOTS_REQUIRED',503)
        refs=[converter.db.collection('appConversionHostingSlots').document(name) for name in dict.fromkeys(slots)]
        @firestore.transactional
        def allocate(transaction):
            rows=[ref.get(transaction=transaction) for ref in refs]
            for ref,row in zip(refs,rows):
                if row.exists and row.to_dict().get('job_id')==job['id']:return ref.id
            for ref,row in zip(refs,rows):
                if not row.exists:
                    transaction.create(ref,{'job_id':job['id'],'owner_id':job['owner_id'],'assigned_at':time.time()})
                    return ref.id
            fail('플랫폼 실행 공간이 모두 사용 중입니다. 운영자에게 공간 추가를 요청하거나 직접 호스팅 주소를 입력해 주세요.','HOSTING_CAPACITY_FULL',503)
        return allocate(converter.db.transaction())
    def build(self,converter,job):
        attempt=hashlib.sha256(os.urandom(32)).hexdigest()[:20]
        source=self.bucket.blob(job['id']+'/'+attempt+'/source.zip')
        source.upload_from_string(converter.materials._read_bytes('app-conversions/'+job['id']+'/source.zip'),if_generation_match=0)
        output=self.bucket.blob(job['id']+'/'+attempt+'/result.zip')
        env=[{'name':'SOURCE_URL','value':self.signed(source,'GET')},{'name':'RESULT_URL','value':self.signed(output,'PUT')}]
        deadline=time.monotonic()+1500
        operation=self.request('run.googleapis.com',f'/v2/projects/{self.project}/locations/{self.region}/jobs/thinkgrow-converter-build:run','POST',{'overrides':{'containerOverrides':[{'env':env}],'taskCount':1,'timeout':'1500s'}})
        self.wait('run.googleapis.com',operation)
        while not output.exists():
            if time.monotonic()>=deadline:fail('빌드 결과가 도착하지 않았습니다.','BUILD_RESULT_TIMEOUT',504)
            time.sleep(3)
        output.reload()
        if output.size>512*1024*1024:fail('빌드 결과가 너무 큽니다.')
        raw=output.download_as_bytes(if_generation_match=output.generation)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if len(z.namelist())!=len(set(z.namelist())):fail('빌드 결과에 중복된 파일이 있습니다.')
            descriptor=json.loads(z.read('_thinkgrow_result.json'))
            if descriptor.get('kind')=='error':fail('앱 빌드가 실패했습니다. '+str(descriptor.get('code',''))[:80],'APP_BUILD_FAILED')
            if descriptor.get('kind')=='static':
                files=unpack(raw);files.pop('_thinkgrow_result.json',None)
                return converter.finish(job,*package(localize_external(files),job['title']))
        if job['hosting']!='platform':fail('서버형 앱의 HTTPS 운영 주소가 필요합니다.','HOSTED_URL_REQUIRED')
        url=self.deploy(job,raw,self.hosting_slot(converter,job))
        return converter.finish(job,*hosted_package(url,job['title']))
    def deploy(self,job,raw,service):
        if service not in os.environ.get('THINKGROW_CONVERTER_HOST_SLOTS','').split(',') or not re.fullmatch(r'tg-app-slot-[0-9]{2,4}',service):
            fail('승인된 실행 공간이 아닙니다.','HOSTING_SLOT_INVALID',403)
        base=os.environ['THINKGROW_CONVERTER_NODE_IMAGE']
        if not re.fullmatch(r'[^\s]+@sha256:[a-f0-9]{64}',base):fail('고정된 Node 런타임 이미지가 필요합니다.')
        context=io.BytesIO();total=0
        with tarfile.open(fileobj=context,mode='w:gz') as target,zipfile.ZipFile(io.BytesIO(raw)) as source:
            for entry in source.infolist():
                name=entry.filename
                if name in {'Dockerfile','.dockerignore','_thinkgrow_result.json'} or entry.is_dir():continue
                if len(name)>500 or any(ord(c)<32 for c in name) or '\\' in name or ':' in name or name.startswith('/') or any(p in {'..','.'} for p in name.split('/')):fail('서버 빌드 결과 경로가 올바르지 않습니다.')
                if (entry.external_attr>>16)&0o170000==0o120000:
                    link=source.read(entry).decode('utf-8')
                    normalized=posixpath.normpath(posixpath.join(posixpath.dirname(name),link))
                    if link.startswith('/') or '\\' in link or normalized.startswith('../') or normalized=='..':fail('서버 빌드 결과 링크가 외부를 참조합니다.')
                    item=tarfile.TarInfo(name);item.type=tarfile.SYMTYPE;item.linkname=link;target.addfile(item);continue
                total+=entry.file_size
                if total>512*1024*1024:fail('서버 빌드 결과가 너무 큽니다.')
                item=tarfile.TarInfo(name);item.size=entry.file_size;item.mode=0o755 if (entry.external_attr>>16)&0o111 else 0o644
                target.addfile(item,source.open(entry))
            recipe=('FROM '+base+'\nWORKDIR /app\nCOPY --chown=node:node . .\nUSER node\nENV NODE_ENV=production PORT=8080 HOSTNAME=0.0.0.0\nEXPOSE 8080\nCMD ["npm","start"]\n').encode()
            item=tarfile.TarInfo('Dockerfile');item.size=len(recipe);target.addfile(item,io.BytesIO(recipe))
        digest=hashlib.sha256(context.getvalue()).hexdigest();blob=self.bucket.blob(job['id']+'/'+digest+'/context.tgz')
        blob.upload_from_string(context.getvalue(),if_generation_match=0);blob.reload()
        image=f'{self.region}-docker.pkg.dev/{self.project}/thinkgrow-apps/app-{job["id"]}:{digest}'
        spec={'serviceAccount':f'projects/{self.project}/serviceAccounts/'+os.environ['THINKGROW_CONVERTER_PACKAGER_SA'],
              'source':{'storageSource':{'bucket':self.bucket_name,'object':blob.name,'generation':str(blob.generation)}},
              'steps':[{'name':'gcr.io/cloud-builders/docker','args':['build','-t',image,'.']}],
              'images':[image],'options':{'logging':'CLOUD_LOGGING_ONLY'},'timeout':'600s'}
        operation=self.request('cloudbuild.googleapis.com',f'/v1/projects/{self.project}/locations/{self.region}/builds','POST',spec)
        build=self.wait_build(operation)
        from .server_game_build import verified_image
        immutable=verified_image(build,image)
        spec={'description':'ThinkGrow isolated converted application','ingress':'INGRESS_TRAFFIC_ALL',
              'template':{'serviceAccount':self.runtime,'timeout':'60s','maxInstanceRequestConcurrency':16,
                          'scaling':{'minInstanceCount':0,'maxInstanceCount':2},
                          'containers':[{'image':immutable,'ports':[{'containerPort':8080}],
                                         'resources':{'limits':{'cpu':'1','memory':'512Mi'}}}]}}
        path=f'/v2/projects/{self.project}/locations/{self.region}/services/{service}'
        existing=self.request('run.googleapis.com',path)
        if existing.get('template',{}).get('serviceAccount')!=self.runtime:
            fail('기존 앱 실행 계정이 예상과 다릅니다.','APP_RUNTIME_MISMATCH',409)
        operation=self.request('run.googleapis.com',path+'?updateMask=template,description,ingress','PATCH',spec)
        result=self.wait('run.googleapis.com',operation)
        if (result.get('template',{}).get('serviceAccount')!=self.runtime or
                result.get('template',{}).get('containers',[{}])[0].get('image')!=immutable or not result.get('uri','').startswith('https://')):
            fail('배포된 앱의 실행 계정·이미지·주소를 확인하지 못했습니다.')
        operation=self.request('run.googleapis.com',path+'?updateMask=invokerIamDisabled','PATCH',{'invokerIamDisabled':True})
        result=self.wait('run.googleapis.com',operation)
        if not result.get('invokerIamDisabled'):fail('앱 미리보기 공개 설정을 확인하지 못했습니다.')
        return result['uri']
