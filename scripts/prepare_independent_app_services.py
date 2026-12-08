"""Prepare authenticated-only Cloud Run services and exact OIDC settings. Does not publish the apps."""
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.firebase_deploy import PROJECT, REGION
from scripts.public_origin import OIDC_ISSUER
from scripts.school_signup_release import GcloudClient

RUN=ROOT/'.mece/runs/B21-B22-RELEASE-20261029'
APPS={'b21':'b21-school-operations','b22':'b22-transition-support'}

def main():
    client=GcloudClient();builds=json.loads((RUN/'builds.json').read_text(encoding='utf-8'))
    infrastructure=json.loads((RUN/'infrastructure.json').read_text(encoding='utf-8'));rows={}
    for short,app in APPS.items():
        image=builds[short].get('image')
        if builds[short].get('status')!='SUCCESS' or not image:raise RuntimeError('App image is not ready')
        path=f'/v2/projects/{PROJECT}/locations/{REGION}/services/{app}'
        email=infrastructure['apps'][short]['service_account']
        prefix=short.upper()
        env={prefix+'_ENV':'production',prefix+'_STORAGE_TYPE':'firestore',prefix+'_FIRESTORE_DATABASE_ID':app,'GOOGLE_CLOUD_PROJECT':PROJECT}
        def template(values):
            return {'serviceAccount':email,'scaling':{'minInstanceCount':0,'maxInstanceCount':2},'timeout':'120s',
                'containers':[{'image':image,'env':values,'resources':{'limits':{'cpu':'1','memory':'512Mi'},'cpuIdle':True,'startupCpuBoost':False}}]}
        service=client.optional('run.googleapis.com',path)
        if service is None:
            operation=client.request('run.googleapis.com',f'/v2/projects/{PROJECT}/locations/{REGION}/services?serviceId='+app,'POST',{
                'ingress':'INGRESS_TRAFFIC_ALL','template':template([{'name':name,'value':value} for name,value in env.items()])})
            client.wait('run.googleapis.com',operation['name'],'v2');service=client.request('run.googleapis.com',path)
        if service['template'].get('serviceAccount')!=email:raise RuntimeError('Existing service identity differs')
        policy=client.request('run.googleapis.com',path+':getIamPolicy')
        if any('allUsers' in binding.get('members',[]) or 'allAuthenticatedUsers' in binding.get('members',[]) for binding in policy.get('bindings',[])):
            raise RuntimeError('A service is already public; review before changing its configuration')
        origin=service['uri']
        env.update({prefix+'_PUBLIC_ORIGIN':origin,prefix+'_AUTH_MODE':'thinkgrow_oidc',
            prefix+'_OIDC_ISSUER':OIDC_ISSUER,
            prefix+'_OIDC_CLIENT_ID':'thinkgrow-'+short+'-v1',prefix+'_OIDC_REDIRECT_URI':origin+'/api/auth/oidc/callback'})
        secret='thinkgrow-'+short+'-client-secret'
        values=[{'name':name,'value':value} for name,value in env.items()]
        values.append({'name':prefix+'_OIDC_CLIENT_SECRET','valueSource':{'secretKeyRef':{
            'secret':f'projects/{PROJECT}/secrets/{secret}','version':infrastructure['secret_versions'][secret]}}})
        operation=client.request('run.googleapis.com',path+'?updateMask=template','PATCH',{'template':template(values)})
        client.wait('run.googleapis.com',operation['name'],'v2');service=client.request('run.googleapis.com',path)
        rows[short]={'service':app,'origin':origin,'redirect_uri':env[prefix+'_OIDC_REDIRECT_URI'],'client_id':env[prefix+'_OIDC_CLIENT_ID'],
            'image':image,'revision':service['latestReadyRevision'],'private_until_verification':True}
        (RUN/'services.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
        print(short+': private service ready with dedicated database and pinned login secret',flush=True)

if __name__=='__main__':main()
