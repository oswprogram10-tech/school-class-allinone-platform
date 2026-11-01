"""Build independent B21/B22 images from explicit public source files only."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import time
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.firebase_deploy import PROJECT, REGION, BUILDER
from scripts.school_signup_release import GcloudClient

RECEIPT=ROOT/'.mece/runs/B21-B22-RELEASE-20261029/builds.json'
APPS={'b21':'b21-school-operations','b22':'b22-transition-support'}

def save(rows):
    RECEIPT.parent.mkdir(parents=True,exist_ok=True)
    RECEIPT.write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')

def archive(app):
    folder=ROOT/'apps'/app
    files=[folder/name for name in ['Dockerfile','.dockerignore','package.json','package-lock.json']]
    for directory in ['src','public']:
        files.extend(path for path in (folder/directory).rglob('*') if path.is_file() and path.suffix in {'.js','.css','.html','.svg','.png'})
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode='w:gz') as bundle:
        for path in sorted(files):
            if path.is_symlink():raise RuntimeError('Symlink build source refused')
            raw=path.read_bytes();info=tarfile.TarInfo(path.relative_to(folder).as_posix());info.size=len(raw);info.mode=0o644
            bundle.addfile(info,io.BytesIO(raw))
    return stream.getvalue(),len(files)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    client=GcloudClient();rows=json.loads(RECEIPT.read_text(encoding='utf-8')) if RECEIPT.exists() else {}
    for short,app in APPS.items():
        if short in rows:
            if not args.resume:raise RuntimeError('Recorded build exists; inspect it and use --resume')
            continue
        content,count=archive(app);digest=hashlib.sha256(content).hexdigest();obj=f'sources/apps/{short}/{digest}.tar.gz'
        client.request('storage.googleapis.com',f'/upload/storage/v1/b/{PROJECT}-builds/o?uploadType=media&ifGenerationMatch=0&name='+quote(obj,safe=''),'POST',raw=content,content_type='application/gzip')
        image=f'{REGION}-docker.pkg.dev/{PROJECT}/thinkgrowing/{short}:{digest[:16]}'
        op=client.request('cloudbuild.googleapis.com',f'/v1/projects/{PROJECT}/locations/{REGION}/builds','POST',{
            'source':{'storageSource':{'bucket':PROJECT+'-builds','object':obj}},
            'steps':[{'name':'gcr.io/cloud-builders/docker','args':['build','-f','Dockerfile','-t',image,'.']}],
            'images':[image],'serviceAccount':f'projects/{PROJECT}/serviceAccounts/{BUILDER}',
            'options':{'logging':'CLOUD_LOGGING_ONLY'},'timeout':'1200s'})
        rows[short]={'operation':op['name'],'image_tag':image,'source_sha256':digest,'source_files':count};save(rows)
        print(short+': Cloud Build submitted',flush=True)
    for short,row in rows.items():
        if row.get('status')=='SUCCESS':continue
        builds=client.request('cloudbuild.googleapis.com',f'/v1/projects/{PROJECT}/locations/{REGION}/builds?pageSize=100').get('builds',[])
        result=next(build for build in builds if row['image_tag'] in build.get('images',[]));build_id=result['id']
        row['build_id']=build_id;save(rows)
        deadline=time.monotonic()+1200
        while True:
            build=client.request('cloudbuild.googleapis.com',f'/v1/projects/{PROJECT}/locations/{REGION}/builds/{build_id}')
            if build.get('status') not in {'QUEUED','WORKING','STATUS_UNKNOWN'}:break
            if time.monotonic()>deadline:raise RuntimeError('Build still running; resume without submitting another build')
            time.sleep(5)
        if build.get('status')!='SUCCESS':raise RuntimeError(short+' build did not succeed: '+build.get('status','unknown'))
        row.update(status='SUCCESS',build_id=build_id,image=row['image_tag'].rsplit(':',1)[0]+'@'+build['results']['images'][0]['digest']);save(rows)
        print(short+': image build succeeded',flush=True)

if __name__=='__main__':main()
