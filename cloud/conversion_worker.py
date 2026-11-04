"""Dedicated conversion worker: python -m cloud.conversion_worker [--job ID].

Run on a separate disposable Linux builder, never inside the production API
container. Uploaded scripts run in constrained containers without cloud secrets.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from .app_converter import AppConverter, analyze, unpack, package, hosted_package, fail, localize_external
from .config import Settings
from .service_container import CloudServices


def build(converter,job):
    if os.environ.get('THINKGROW_CONVERTER_BACKEND')=='cloud-run-job':
        from .converter_cloud import CloudBuilder
        return CloudBuilder().build(converter,job)
    image=os.environ.get('THINKGROW_CONVERTER_NODE_IMAGE','')
    network=os.environ.get('THINKGROW_CONVERTER_BUILD_NETWORK','')
    if not re.fullmatch(r'[^\s]+@sha256:[a-f0-9]{64}',image) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',network):
        fail('빌드 실행기의 고정 Node 이미지와 제한된 패키지 다운로드 네트워크 설정이 필요합니다.','BUILDER_NOT_CONFIGURED',503)
    raw=converter.materials._read_bytes('app-conversions/'+job['id']+'/source.zip')
    files=unpack(raw)
    if 'package-lock.json' not in files:fail('재현 가능한 빌드를 위해 package-lock.json이 필요합니다.','LOCKFILE_REQUIRED')
    with tempfile.TemporaryDirectory(prefix='tg-build-') as directory:
        workspace=Path(directory)
        for name,data in files.items():
            dest=workspace/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
        # Dedicated builder account must own this workspace. Never mount the
        # Docker socket, cloud credentials, the API source, or the host home.
        common=['docker','run','--rm','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges',
                '--pids-limit=128','--memory=2g','--cpus=2','--user',f'{os.getuid()}:{os.getgid()}',
                '--mount',f'type=bind,src={workspace},dst=/workspace','--workdir','/workspace',
                '--tmpfs','/tmp:rw,nosuid,nodev,size=256m','--env','HOME=/tmp',
                '--env','NEXT_TELEMETRY_DISABLED=1','--env','CI=1']
        subprocess.run(common+['--network',network,image,'npm','ci','--ignore-scripts','--no-audit','--no-fund'],check=True,timeout=600,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(common+['--network','none',image,'npm','run','build'],check=True,timeout=600,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        output={}
        for prefix in ['out','dist','build']:
            root=workspace/prefix
            if not (root/'index.html').is_file():continue
            for path in root.rglob('*'):
                if path.is_symlink():fail('빌드 결과에 심볼릭 링크가 있습니다.')
                if path.is_file():
                    if len(output)>=512 or path.stat().st_size>16*1024*1024:fail('빌드 결과 크기가 허용 범위를 넘었습니다.')
                    output[path.relative_to(root).as_posix()]=path.read_bytes()
            if sum(map(len,output.values()))>64*1024*1024:fail('빌드 결과 크기가 허용 범위를 넘었습니다.')
            return converter.finish(job,*package(localize_external(output),job['title']))
        if job['hosting']!='platform':fail('서버형 앱은 직접 운영하는 HTTPS 주소를 입력하거나 플랫폼 호스팅을 선택해 주세요.','HOSTED_URL_REQUIRED')
        deploy=Path(os.environ.get('THINKGROW_CONVERTER_DEPLOY_HOOK',''))
        if not deploy.is_absolute() or not deploy.is_file():fail('서버형 앱 호스팅 실행기 설정이 필요합니다.','HOSTING_NOT_CONFIGURED',503)
        # Host-owned executable; no shell or user-provided command. Implement the
        # JSON contract documented in docs/app-converter-operations.md.
        request={'job_id':job['id'],'source_sha256':job.get('source_sha256'),'framework':job['framework'],
                 'workspace':str(workspace),'port':3000,'service_account':'none','secrets':[]}
        result=subprocess.run([str(deploy)],input=json.dumps(request).encode(),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=900)
        response=json.loads(result.stdout)
        return converter.finish(job,*hosted_package(response['url'],job['title']))


def run_job(converter,job):
    # Atomic create prevents concurrent workers from executing the same job.
    claim=converter.db.collection('appConversionClaims').document(job['id'])
    token=uuid.uuid4().hex
    from google.cloud import firestore
    @firestore.transactional
    def acquire(transaction):
        current=claim.get(transaction=transaction)
        if current.exists and current.to_dict().get('lease_until',0)>time.time():return False
        transaction.set(claim,{'job_id':job['id'],'worker':token,'lease_until':time.time()+3600})
        return True
    if not acquire(converter.db.transaction()):return
    try:
        if job['status']=='queued':job=converter.convert(job)
        if job['status']=='awaiting_build':job=build(converter,job)
    except Exception as error:
        # Do not persist stdout, stack traces, source text, URLs or credentials.
        job.update(status='needs_attention',error_code=getattr(error,'code','BUILD_FAILED'),
                   error_message=str(error) if hasattr(error,'code') else '빌드를 완료하지 못했습니다. 빌드 명령과 지원 런타임을 확인해 주세요.')
        converter.db.collection('appConversions').document(job['id']).set(job)
    finally:
        current=claim.get()
        if current.exists and current.to_dict().get('worker')==token:claim.delete()


def run_next_job(converter,job_id=None):
    jobs=[s.to_dict() for s in converter.db.collection('appConversions').where('status','in',['queued','awaiting_build']).stream()]
    jobs.sort(key=lambda j:j.get('created_at',''))
    for job in jobs:
        if not job_id or job['id']==job_id:
            run_job(converter,job)
            return job


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--job');args=parser.parse_args()
    import firebase_admin
    from firebase_admin import firestore,storage
    from google.cloud import firestore as firestore_api
    from .class_materials import ClassMaterialsService
    settings=Settings.load()
    app=firebase_admin.initialize_app(options={'projectId':settings.project_id})
    bucket=storage.bucket(os.environ.get('THINKGROW_MEDIA_BUCKET',settings.project_id+'-media'),app=app)
    converter=AppConverter(ClassMaterialsService(firestore.client(app=app),bucket=bucket))
    token=uuid.uuid4().hex;slot=converter.db.collection('appConversionClaims').document('worker-global')
    @firestore_api.transactional
    def reserve(transaction):
        current=slot.get(transaction=transaction)
        if current.exists and current.to_dict().get('lease_until',0)>time.time():return False
        transaction.set(slot,{'worker':token,'lease_until':time.time()+3600});return True
    if not reserve(converter.db.transaction()):return
    try:
        run_next_job(converter,args.job)
    finally:
        current=slot.get()
        if current.exists and current.to_dict().get('worker')==token:slot.delete()

if __name__=='__main__':main()
