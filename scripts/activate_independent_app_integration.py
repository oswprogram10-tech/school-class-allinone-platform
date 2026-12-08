"""Apply the separately human-approved core traffic switch and app login publication."""
import argparse
import json
from pathlib import Path
import sys
import time

import requests

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.firebase_deploy import PROJECT,REGION,bind
from scripts.public_origin import PUBLIC_ORIGIN
from scripts.school_signup_release import GcloudClient,route
from scripts.stage_app_identity_core import CORE,RUN,checks,one_revision

def remove_public_invoker(client,path):
    policy=client.request('run.googleapis.com',path+':getIamPolicy')
    for row in policy.get('bindings',[]):
        if row.get('role')=='roles/run.invoker' and not row.get('condition'):
            row['members']=[member for member in row.get('members',[]) if member!='allUsers']
    policy['bindings']=[row for row in policy.get('bindings',[]) if row.get('members')]
    client.request('run.googleapis.com',path+':setIamPolicy','POST',{'policy':policy})

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--candidate',required=True);args=parser.parse_args()
    client=GcloudClient();path=RUN/'core-candidate.json'
    receipt=json.loads(path.read_text(encoding='utf-8'));services=json.loads((RUN/'services.json').read_text(encoding='utf-8'))
    if receipt['candidate_revision'].rsplit('/',1)[-1]!=args.candidate:raise RuntimeError('Approved candidate differs from prepared candidate')
    service=client.request('run.googleapis.com',CORE)
    if one_revision(service)!=receipt['previous_revision']:raise RuntimeError('Production changed after preparation; review before switching')
    candidate=client.request('run.googleapis.com','/v2/'+receipt['candidate_revision'])
    prior=client.request('run.googleapis.com','/v2/'+receipt['previous_revision'])
    if candidate['containers'][0]['image']!=receipt['image']:raise RuntimeError('Prepared image changed')
    old={row['name']:row for row in prior['containers'][0].get('env',[]) if not row['name'].startswith('THINKGROW_OIDC_')}
    new={row['name']:row for row in candidate['containers'][0].get('env',[]) if not row['name'].startswith('THINKGROW_OIDC_')}
    if old!=new or candidate.get('serviceAccount')!=prior.get('serviceAccount'):raise RuntimeError('Unrelated core runtime setting changed')
    app_paths={};newly_public=[];switched=False
    for short,row in services.items():
        if row['service'] not in {'b21-school-operations','b22-transition-support'}:raise RuntimeError('Unexpected app service')
        app_path=f'/v2/projects/{PROJECT}/locations/{REGION}/services/{row["service"]}'
        actual=client.request('run.googleapis.com',app_path)
        if actual['uri']!=row['origin'] or actual['template']['serviceAccount']!=f'{short}-app-runtime@{PROJECT}.iam.gserviceaccount.com':raise RuntimeError('App identity or origin differs')
        if actual['template']['containers'][0]['image']!=row['image']:raise RuntimeError('App image differs')
        app_paths[short]=app_path
    try:
        route(client,receipt['candidate_revision']);switched=True
        receipt['hosting_checks']=checks(PUBLIC_ORIGIN)
        receipt['direct_checks']=checks(service['uri'])
        app_checks={}
        for short,row in services.items():
            policy=client.request('run.googleapis.com',app_paths[short]+':getIamPolicy')
            public=any(binding.get('role')=='roles/run.invoker' and 'allUsers' in binding.get('members',[]) for binding in policy.get('bindings',[]))
            bind(client,'run.googleapis.com',app_paths[short],'roles/run.invoker','allUsers','GET')
            if not public:newly_public.append(app_paths[short])
            for attempt in range(20):
                result=requests.get(row['origin']+'/api/config',timeout=30)
                if result.status_code!=403:break
                time.sleep(2)
            if result.status_code!=200:raise RuntimeError(short+' login entry unavailable')
            config=result.json()
            if short=='b21':
                configured=config.get('auth',{}).get('mode')=='thinkgrow_oidc' and config.get('storage',{}).get('mode')=='firestore' and config.get('devAccounts')==[]
            else:configured=config.get('auth_mode')=='thinkgrow_oidc' and config.get('storage_configured') is True and config.get('mock_auth_enabled') is False
            if not configured:raise RuntimeError(short+' production configuration differs')
            protected='/api/session' if short=='b21' else '/api/auth/me'
            status=requests.get(row['origin']+protected,timeout=30).status_code
            if status!=401:raise RuntimeError(short+' session guard failed')
            app_checks[short]={'config':200,'protected_session':status,'production_auth_storage_confirmed':True}
            row['private_until_verification']=False;row['catalog_advertised']=False
        if one_revision(client.request('run.googleapis.com',CORE))!=receipt['candidate_revision']:raise RuntimeError('Core traffic read-back mismatch')
        receipt.update(activated=True,app_checks=app_checks,public_login_scope_human_approved=True)
        path.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
        (RUN/'services.json').write_text(json.dumps(services,indent=2)+'\n',encoding='utf-8')
        print('Approved core revision is active; app login entries are public and protected APIs require app sessions.',flush=True)
    except Exception:
        try:
            for app_path in newly_public:remove_public_invoker(client,app_path)
        finally:
            if switched:route(client,receipt['previous_revision'])
        raise

if __name__=='__main__':main()
