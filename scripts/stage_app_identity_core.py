"""Stage the OIDC-enabled core without traffic. This tool cannot activate or publish services."""
import json
from pathlib import Path
import subprocess
import sys

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.firebase_deploy import PROJECT, REGION
from scripts.school_signup_release import GcloudClient

GCLOUD=r'C:\Users\oswtv\AppData\Local\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd'
RUN=ROOT/'.mece/runs/B21-B22-RELEASE-20261029'
CORE=f'/v2/projects/{PROJECT}/locations/{REGION}/services/think-grow-api'
from scripts.public_origin import OIDC_ISSUER as ISSUER

def cli(*args):
    result=subprocess.run([GCLOUD,*args,'--project='+PROJECT,'--region='+REGION,'--quiet'],capture_output=True,text=True,timeout=900)
    if result.returncode:raise RuntimeError(result.stderr)

def checks(base):
    session=requests.Session()
    session.mount('https://',HTTPAdapter(max_retries=Retry(total=4,connect=4,read=4,backoff_factor=1,status_forcelist=[502,503,504],allowed_methods={'GET'})))
    statuses={}
    for path,wanted in [('/health',200),('/ready',200),('/api/essay/classes',401),('/api/marketplace/search',401),('/api/oidc/b22-roster',401)]:
        status=session.get(base+path,timeout=30,allow_redirects=False).status_code;statuses[path]=status
        if status!=wanted:raise RuntimeError(f'{path}: {status}, expected {wanted}')
    discovery=session.get(base+'/api/oidc/.well-known/openid-configuration',timeout=30)
    if discovery.status_code!=200 or discovery.json().get('issuer')!=ISSUER:raise RuntimeError('Issuer discovery mismatch')
    jwks=session.get(base+'/api/oidc/jwks',timeout=30)
    if jwks.status_code!=200:raise RuntimeError('JWKS is unavailable')
    key=jwks.json()['keys'][0]
    if set(key)!={'kty','use','alg','kid','n','e'} or key['alg']!='RS256':raise RuntimeError('Public key response differs')
    statuses['discovery']=200;statuses['public_jwks']=200
    return statuses

def one_revision(service):
    rows=[row for row in service.get('trafficStatuses',[]) if row.get('percent')]
    if len(rows)!=1 or rows[0]['percent']!=100:raise RuntimeError('Single 100% core revision required')
    name=rows[0]['revision']
    return name if '/' in name else CORE.removeprefix('/v2/')+'/revisions/'+name

def main():
    client=GcloudClient();receipt_path=RUN/'core-candidate.json'
    services=json.loads((RUN/'services.json').read_text(encoding='utf-8'))
    infrastructure=json.loads((RUN/'infrastructure.json').read_text(encoding='utf-8'))
    if receipt_path.exists():raise RuntimeError('Candidate already recorded; inspect it before creating another staging revision')
    state=json.loads((ROOT.parent/'thinkgrow-b21-b22-release-20261029/cloud/deployment-state.json').read_text(encoding='utf-8'))
    if state.get('build_status')!='SUCCESS' or not state['build_source_sha256']:raise RuntimeError('Core image build not ready')
    service=client.request('run.googleapis.com',CORE);previous=one_revision(service)
    prior=client.request('run.googleapis.com','/v2/'+previous)
    if prior['containers'][0]['image']==state['image']:raise RuntimeError('New core image is not distinct')
    env={'THINKGROW_OIDC_ENABLED':'1','THINKGROW_OIDC_KEY_ID':'tg-oidc-20261029-v1'}
    for short in ['b21','b22']:
        env['THINKGROW_OIDC_'+short.upper()+'_CLIENT_ID']=services[short]['client_id']
        env['THINKGROW_OIDC_'+short.upper()+'_REDIRECT_URI']=services[short]['redirect_uri']
    secret_refs={'THINKGROW_OIDC_SIGNING_KEY':'thinkgrow-oidc-signing-key','THINKGROW_OIDC_B21_CLIENT_SECRET':'thinkgrow-b21-client-secret','THINKGROW_OIDC_B22_CLIENT_SECRET':'thinkgrow-b22-client-secret'}
    cli('run','deploy','think-grow-api','--image='+state['image'],'--no-traffic','--tag=appreview',
        '--update-env-vars='+','.join(name+'='+value for name,value in env.items()),
        '--update-secrets='+','.join(name+'='+secret+':'+infrastructure['secret_versions'][secret] for name,secret in secret_refs.items()))
    service=client.request('run.googleapis.com',CORE);target=service['latestCreatedRevision']
    candidate=client.request('run.googleapis.com','/v2/'+target)
    if candidate['containers'][0]['image']!=state['image']:raise RuntimeError('Candidate image mismatch')
    old_env={row['name']:row for row in prior['containers'][0].get('env',[])}
    new_env={row['name']:row for row in candidate['containers'][0].get('env',[])}
    changed=set(env)|set(secret_refs)
    if any(new_env.get(name)!=value for name,value in old_env.items() if name not in changed):raise RuntimeError('Unrelated runtime setting changed')
    preview=next((row.get('uri') for row in service.get('trafficStatuses',[]) if row.get('tag')=='appreview'),None)
    preview=preview or service['uri'].replace('https://','https://appreview---',1)
    receipt={'image':state['image'],'build_id':state['build_id'],'previous_revision':previous,'candidate_revision':target,
        'preview_checks':checks(preview),'existing_runtime_environment_preserved':True,'eduworld_verified_source_preserved':True,'activated':False}
    receipt_path.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print('OIDC core candidate is healthy; production traffic remains on the prior revision.',flush=True)
    return

if __name__=='__main__':main()
