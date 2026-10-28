"""Verify app IAM with the actual Cloud Run task identity and exact synthetic document IDs."""
import json
from pathlib import Path
import sys
from urllib.parse import quote
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.firebase_deploy import PROJECT, REGION
from scripts.school_signup_release import GcloudClient

def cleanup_document(client,database,run_id):
    path=f'/v1/projects/{PROJECT}/databases/{database}/documents/integrationCanaries/{run_id}'
    row=client.optional('firestore.googleapis.com',path)
    if row:
        fields=row.get('fields',{})
        if fields.get('run_id',{}).get('stringValue')!=run_id or fields.get('synthetic',{}).get('booleanValue') is not True:
            raise RuntimeError('Synthetic cleanup ownership mismatch')
        client.request('firestore.googleapis.com',path+'?currentDocument.updateTime='+quote(row['updateTime'],safe=''),'DELETE')
    if client.optional('firestore.googleapis.com',path):raise RuntimeError('Synthetic document cleanup failed')

def main():
    builds=json.loads((ROOT/'.mece/runs/B21-B22-RELEASE-20261029/builds.json').read_text(encoding='utf-8'))
    client=GcloudClient();checks=[]
    for short,database in [('b21','b21-school-operations'),('b22','b22-transition-support')]:
        if builds[short].get('status')!='SUCCESS':raise RuntimeError('App build is not complete')
        run_id='app-integration-'+uuid.uuid4().hex
        job_id=short+'-storage-check-'+run_id[-8:]
        job=f'projects/{PROJECT}/locations/{REGION}/jobs/{job_id}'
        created=False
        try:
            operation=client.request('run.googleapis.com',f'/v2/projects/{PROJECT}/locations/{REGION}/jobs?jobId='+job_id,'POST',{
                'template':{'taskCount':1,'parallelism':1,'template':{
                    'serviceAccount':f'{short}-app-runtime@{PROJECT}.iam.gserviceaccount.com',
                    'maxRetries':0,'timeout':'180s','containers':[{'image':builds[short]['image'],
                        'command':['node'],'args':['src/verify-storage.js'],
                        'env':[{'name':'GOOGLE_CLOUD_PROJECT','value':PROJECT},{'name':'APP_CANARY_RUN_ID','value':run_id}],
                        'resources':{'limits':{'cpu':'1','memory':'512Mi'}}}]}}})
            created=True
            client.wait('run.googleapis.com',operation['name'],'v2')
            operation=client.request('run.googleapis.com','/v2/'+job+':run','POST',{})
            execution=client.wait('run.googleapis.com',operation['name'],'v2')
            if execution.get('succeededCount')!=1 or execution.get('failedCount',0):
                raise RuntimeError('Storage canary did not succeed')
            checks.append({'app':short,'own_database_read_write':True,'other_app_database_denied':True,
                'thinkgrow_database_denied':True,'execution':execution['name'],'synthetic_cleanup_verified':True})
        except Exception:
            logs=client.request('logging.googleapis.com','/v2/entries:list','POST',{
                'resourceNames':[f'projects/{PROJECT}'],
                'filter':f'resource.type="cloud_run_job" AND resource.labels.job_name="{job_id}"',
                'orderBy':'timestamp desc','pageSize':10})
            for entry in logs.get('entries',[]):
                if entry.get('jsonPayload'):print(json.dumps({'canary_diagnostic':entry['jsonPayload']}),flush=True)
            raise
        finally:
            try:cleanup_document(client,database,run_id)
            finally:
                if created:
                    operation=client.request('run.googleapis.com','/v2/'+job,'DELETE')
                    client.wait('run.googleapis.com',operation['name'],'v2')
        print(short+': real runtime IAM isolation passed; synthetic document and job removed',flush=True)
    output=ROOT/'docs/releases/b21-b22-database-isolation-2026-10-29.json'
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps({'project':PROJECT,'checks':checks,'synthetic_cleanup_verified':True,
        'temporary_jobs_removed':True,'impersonation_tokens_used':False},indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':main()
