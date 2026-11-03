"""Provision only the 20 explicitly approved isolated application services.

Run with the operator's existing gcloud login. Never grants project-wide service
update/policy permissions to the controller. Other IAM members are preserved.
"""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.school_signup_release import GcloudClient
from scripts.firebase_deploy import PROJECT,REGION

OPERATOR=f'tg-app-operator@{PROJECT}.iam.gserviceaccount.com'
RUNTIME=f'tg-app-runtime@{PROJECT}.iam.gserviceaccount.com'
ROLE=f'projects/{PROJECT}/roles/tgAppPublisher'
BASE=f'us-central1-docker.pkg.dev/{PROJECT}/thinkgrow-apps/node-runtime@sha256:7f3a25f15bfca51bafb703ef9a65f2bfad366b68be2dccb65966a3652d9def15'
SLOTS=[f'tg-app-slot-{i:02}' for i in range(1,21)]

def provision(name):
    client=GcloudClient();path=f'/v2/projects/{PROJECT}/locations/{REGION}/services/{name}'
    current=client.optional('run.googleapis.com',path)
    if not current:
        spec={'description':'ThinkGrow reserved isolated application slot','invokerIamDisabled':False,
              'template':{'serviceAccount':RUNTIME,'timeout':'60s',
                          'scaling':{'minInstanceCount':0,'maxInstanceCount':2},
                          'containers':[{'image':BASE,'command':['node'],
                             'args':['-e',"require('http').createServer((req,res)=>{res.writeHead(503);res.end('ThinkGrow reserved application slot');}).listen(8080,'0.0.0.0')"],
                             'ports':[{'containerPort':8080}],
                             'resources':{'limits':{'cpu':'1','memory':'512Mi'}}}]}}
        op=client.request('run.googleapis.com',f'/v2/projects/{PROJECT}/locations/{REGION}/services?serviceId={name}','POST',spec)
        current=client.wait('run.googleapis.com',op['name'],'v2')
    if current.get('template',{}).get('serviceAccount')!=RUNTIME:
        raise RuntimeError('Slot account ownership mismatch: '+name)
    policy=client.request('run.googleapis.com',path+':getIamPolicy?options.requestedPolicyVersion=3')
    member='serviceAccount:'+OPERATOR
    binding=next((row for row in policy.get('bindings',[]) if row['role']==ROLE and not row.get('condition')),None)
    if binding is None:policy.setdefault('bindings',[]).append({'role':ROLE,'members':[member]})
    elif member not in binding.get('members',[]):binding.setdefault('members',[]).append(member)
    client.request('run.googleapis.com',path+':setIamPolicy','POST',{'policy':policy})
    print(json.dumps({'slot':name,'service_scoped_control':True}),flush=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--configure-only',action='store_true');args=parser.parse_args()
    if not args.configure_only:
        with ThreadPoolExecutor(max_workers=5) as pool:list(pool.map(provision,SLOTS))
    client=GcloudClient();path=f'/v2/projects/{PROJECT}/locations/{REGION}/jobs/thinkgrow-app-converter'
    job=client.request('run.googleapis.com',path)
    containers=job['template']['template']['containers']
    env=containers[0].setdefault('env',[])
    env[:]=[item for item in env if item['name']!='THINKGROW_CONVERTER_HOST_SLOTS']
    env.append({'name':'THINKGROW_CONVERTER_HOST_SLOTS','value':','.join(SLOTS)})
    update={key:job[key] for key in ('name','template','labels','annotations','etag') if key in job}
    op=client.request('run.googleapis.com',path,'PATCH',update)
    client.wait('run.googleapis.com',op['name'],'v2')
    # Remove only our ineffective project bindings; Cloud Run does not expose
    # resource.name for these checks. The effective grants above are per service.
    policy=client.request('cloudresourcemanager.googleapis.com',f'/v1/projects/{PROJECT}:getIamPolicy','POST',
                          {'options':{'requestedPolicyVersion':3}})
    changed=False;bindings=[]
    for binding in policy.get('bindings',[]):
        if binding['role']==ROLE and binding.get('condition',{}).get('title') in {
                'converted-app-publication-only','converted-app-create-publication-name'}:
            before=binding.get('members',[])
            binding['members']=[member for member in before if member!='serviceAccount:'+OPERATOR]
            changed=changed or binding['members']!=before
            if not binding['members']:continue
        bindings.append(binding)
    if changed:
        policy['bindings']=bindings
        client.request('cloudresourcemanager.googleapis.com',f'/v1/projects/{PROJECT}:setIamPolicy','POST',{'policy':policy})
    print(json.dumps({'slots_configured':len(SLOTS),'project_service_update_grant':False}),flush=True)

if __name__=='__main__':main()
