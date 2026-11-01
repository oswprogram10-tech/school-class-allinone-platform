"""Enable expiration cleanup only for the newly introduced OIDC/app session collections."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.firebase_deploy import PROJECT
from scripts.school_signup_release import GcloudClient

FIELDS=[('(default)','oidcAuthorizationCodes','expires_at'),('(default)','oidcAccessTokens','expires_at'),
    ('b21-school-operations','authFlows','expiresAt'),('b21-school-operations','sessions','expiresAt'),
    ('b22-transition-support','authFlows','expiresAt'),('b22-transition-support','authSessions','expires_at')]

def main():
    client=GcloudClient();rows=[]
    for database,collection,field in FIELDS:
        name=f'projects/{PROJECT}/databases/{database}/collectionGroups/{collection}/fields/{field}'
        current=client.request('firestore.googleapis.com','/v1/'+name)
        state=current.get('ttlConfig',{}).get('state')
        if state not in {'ACTIVE','CREATING'}:
            operation=client.request('firestore.googleapis.com','/v1/'+name+'?updateMask=ttlConfig','PATCH',{'name':name,'ttlConfig':{}})
            rows.append({'database':database,'collection':collection,'field':field,'operation':operation.get('name'),'state':'REQUESTED'})
        else:rows.append({'database':database,'collection':collection,'field':field,'state':state})
    output=ROOT/'.mece/runs/B21-B22-RELEASE-20261029/auth-ttl.json'
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
    print('OIDC/app-session TTL requested or already enabled; application expiry checks remain authoritative.',flush=True)

if __name__=='__main__':main()
