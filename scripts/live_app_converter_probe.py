"""Synthetic-only conversion probe; never creates school/teacher memberships.

Uses real conversion jobs, then withdraws only its own temporary materials.
Production authentication/approval remains a separate normal release probe.
"""
import argparse,base64,json,secrets,sys,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.firebase_deploy import Client,admin_app,PROJECT,REGION
from scripts.school_signup_release import GcloudClient
from cloud.app_converter import AppConverter
from cloud.class_materials import ClassMaterialsService


def main():
    from firebase_admin import firestore,storage
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['fixture','static','next','url-copy','url-link','git','retry','resume','inspect','verify','cleanup'])
    parser.add_argument('--url');parser.add_argument('--ref',default='main');parser.add_argument('--job');args=parser.parse_args()
    directory=ROOT/'.build';directory.mkdir(exist_ok=True);state_file=directory/'converter-smoke.json'
    state=json.loads(state_file.read_text(encoding='utf-8')) if state_file.exists() else {'owner':'converter-smoke-'+secrets.token_hex(8),'jobs':[],'checks':[]}
    if not state['owner'].startswith('converter-smoke-'):raise RuntimeError('Not a synthetic probe state')
    client=GcloudClient();app=admin_app(client);db=firestore.client(app=app);bucket=storage.bucket(PROJECT+'-media',app=app)
    materials=ClassMaterialsService(db,bucket);converter=AppConverter(materials)
    owner={'id':state['owner'],'role':'teacher'};reviewer={'id':state['owner']+'-reviewer','role':'teacher'}
    def save():
        if state_file.exists():
            latest=json.loads(state_file.read_text(encoding='utf-8'))
            if latest['owner']!=state['owner']:raise RuntimeError('Probe state owner changed')
            state['jobs']=list(dict.fromkeys(latest['jobs']+state['jobs']))
            state['checks']=[json.loads(item) for item in dict.fromkeys(json.dumps(item,sort_keys=True) for item in latest['checks']+state['checks'])]
        state_file.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
    if args.command=='inspect':
        for job_id in state['jobs']:
            job=converter.get(owner,job_id)
            print(json.dumps({key:job.get(key) for key in ('id','status','error_code','error_message','material_id','updated_at')}))
        return
    if args.command=='fixture':
        from scripts.provision_converter_slots import BASE,RUNTIME
        slot='tg-app-slot-20';ref=db.collection('appConversionHostingSlots').document(slot);snap=ref.get()
        marker=state['owner']+'-fixture'
        if snap.exists:
            if snap.to_dict().get('job_id')!=marker:raise RuntimeError('Fixture slot already allocated')
        else:ref.create({'job_id':marker,'owner_id':state['owner'],'assigned_at':time.time()})
        path=f'/v2/projects/{PROJECT}/locations/{REGION}/services/{slot}'
        current=client.request('run.googleapis.com',path)
        if current.get('template',{}).get('serviceAccount')!=RUNTIME:raise RuntimeError('Fixture runtime account mismatch')
        script="require('http').createServer((req,res)=>{const js=req.url==='/app.js';res.writeHead(200,{'Content-Type':js?'application/javascript':'text/html'});res.end(js?'document.body.dataset.loaded=\"yes\"':'<!doctype html><h1>ThinkGrow synthetic static URL</h1><script src=\"/app.js\"></script>');}).listen(8080,'0.0.0.0')"
        spec={'description':'ThinkGrow synthetic URL fixture '+state['owner'],'invokerIamDisabled':True,
              'template':{'serviceAccount':RUNTIME,'timeout':'60s','scaling':{'minInstanceCount':0,'maxInstanceCount':2},
                          'containers':[{'image':BASE,'command':['node'],'args':['-e',script],
                                         'ports':[{'containerPort':8080}],'resources':{'limits':{'cpu':'1','memory':'512Mi'}}}]}}
        op=client.request('run.googleapis.com',path+'?updateMask=template,description,invokerIamDisabled','PATCH',spec)
        result=client.wait('run.googleapis.com',op['name'],'v2')
        state['fixture_uri']=result['uri'];save();print(json.dumps({'synthetic_fixture':result['uri']}));return
    if args.command=='cleanup':
        for job_id in state['jobs']:
            snap=db.collection('appConversions').document(job_id).get()
            if not snap.exists:continue
            job=snap.to_dict()
            if job.get('owner_id')!=state['owner'] or not job.get('title','').startswith('합성 변환 검증'):raise RuntimeError('Refusing non-synthetic cleanup')
            if job.get('material_id'):materials.withdraw(owner,job['material_id'])
            db.collection('appConversions').document(job_id).update({'status':'test_retired'})
        from scripts.provision_converter_slots import BASE,RUNTIME,SLOTS
        reset=[]
        for slot in SLOTS:
            ref=db.collection('appConversionHostingSlots').document(slot);snap=ref.get()
            if not snap.exists or snap.to_dict().get('owner_id')!=state['owner']:continue
            claimed=snap.to_dict()
            if claimed.get('job_id') not in state['jobs']+[state['owner']+'-fixture']:
                raise RuntimeError('Unexpected synthetic slot ownership')
            path=f'/v2/projects/{PROJECT}/locations/{REGION}/services/{slot}'
            current=client.request('run.googleapis.com',path)
            if current.get('template',{}).get('serviceAccount')!=RUNTIME:raise RuntimeError('Cleanup runtime mismatch')
            spec={'description':'ThinkGrow reserved isolated application slot','invokerIamDisabled':False,
                  'template':{'serviceAccount':RUNTIME,'timeout':'60s','scaling':{'minInstanceCount':0,'maxInstanceCount':2},
                              'containers':[{'image':BASE,'command':['node'],
                                'args':['-e',"require('http').createServer((req,res)=>{res.writeHead(503);res.end('ThinkGrow reserved application slot');}).listen(8080,'0.0.0.0')"],
                                'ports':[{'containerPort':8080}],'resources':{'limits':{'cpu':'1','memory':'512Mi'}}}]}}
            op=client.request('run.googleapis.com',path+'?updateMask=template,description,invokerIamDisabled','PATCH',spec)
            result=client.wait('run.googleapis.com',op['name'],'v2')
            if result.get('invokerIamDisabled'):raise RuntimeError('Synthetic service is still public')
            if ref.get().to_dict()!=claimed:raise RuntimeError('Slot ownership changed during cleanup')
            ref.delete();reset.append(slot)
        state.update(materials_withdrawn=True,synthetic_jobs_retired=True,slots_reset=reset);save()
        print(json.dumps({'synthetic_materials_withdrawn':True,'synthetic_jobs_retired':True,'slots_reset':reset}));return
    if args.command=='verify':
        for job_id in state['jobs']:
            job=converter.get(owner,job_id)
            if job_id in state.get('expected_rejections',{}):
                if job.get('status')!='needs_attention' or job.get('error_code')!=state['expected_rejections'][job_id]:
                    raise RuntimeError('Expected invalid source rejection was not preserved')
                state['checks'].append({'job':job_id,'expected_source_rejection':job['error_code'],
                                        'message':job.get('error_message','')});continue
            if job['status']=='approved':continue
            if job['status']!='ready':raise RuntimeError('Job not ready: '+job_id+' '+job['status']+' '+job.get('error_message',''))
            try:converter.approve(owner,job_id)
            except Exception:pass
            else:raise RuntimeError('Self approval was accepted')
            converter.preview(reviewer,job_id)
            result=converter.approve(reviewer,job_id)
            if materials.item(reviewer,result['material_id'])['review_status']!='approved':raise RuntimeError('Independent publication failed')
            materials.withdraw(owner,result['material_id'])
            state['checks'].append({'job':job_id,'independent_approval':True,'material_withdrawn':True,'sha256':job['sha256'],'network':job['manifest']['network'],'runtime':job['manifest']['runtime']})
        save();print(json.dumps(state['checks']));return
    payload={'kind':'zip','title':'합성 변환 검증 '+args.command,'rights_confirmed':True,'hosting':'platform'}
    if args.command=='static':
        files={'index.html':b'<h1>ThinkGrow synthetic static conversion check</h1><script src="app.js"></script>','app.js':b'console.log("Synthetic only")'}
    elif args.command=='next':
        source=directory/'next-smoke'
        files={p.relative_to(source).as_posix():p.read_bytes() for p in source.rglob('*') if p.is_file() and 'node_modules' not in p.parts}
    elif args.command in {'url-copy','url-link'}:
        payload.update(kind='url',url=args.url,url_mode='copy' if args.command=='url-copy' else 'link');files=None
    elif args.command in {'retry','resume'}:files=None
    else:payload.update(kind='git',url=args.url,ref=args.ref);files=None
    if files is not None:payload['zip_base64']=base64.b64encode(converter.source_zip(files)).decode()
    if args.command in {'retry','resume'}:
        if args.job not in state['jobs']:raise RuntimeError('Retry target is not owned by this synthetic probe')
        job=converter.retry(owner,args.job,{}) if args.command=='retry' else converter.get(owner,args.job)
    else:
        job=converter.create(owner,payload);state['jobs'].append(job['id']);save()
    client.request('run.googleapis.com',f'/v2/projects/{PROJECT}/locations/{REGION}/jobs/thinkgrow-app-converter:run','POST',{'overrides':{'containerOverrides':[{'args':['python','-m','cloud.conversion_worker','--job',job['id']]}],'taskCount':1}})
    deadline=time.monotonic()+3000
    while time.monotonic()<deadline:
        job=converter.get(owner,job['id'])
        if job['status'] in {'ready','approved'}:
            state['checks'].append({'job':job['id'],'input':args.command,'conversion':'passed','manifest':job['manifest']});save()
            print(json.dumps({'id':job['id'],'status':job['status'],'manifest':job['manifest']}));return
        if job['status']=='needs_attention':raise RuntimeError(job.get('error_code','')+': '+job.get('error_message',''))
        time.sleep(3)
    raise RuntimeError('Synthetic conversion timed out; exact job retained for inspection')

if __name__=='__main__':main()
