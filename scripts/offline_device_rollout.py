"""Isolated offline registration rollout. Default: read-only plan, --apply publishes.

Only a new dedicated Cloud Run service, its one credential secret, and the
/api/offline/** Hosting rewrite are changed. The main API is never deployed.
"""
import argparse
import base64
import copy
import gzip
import hashlib
import importlib.util
import io
import json
import re
from pathlib import Path
import sys
import tarfile
import time
import urllib.parse
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.firebase_deploy import Client,CloudError,PROJECT,NUMBER,REGION,RUNTIME,BUILDER,bind,current_traffic_revision
from scripts.firebase_prepare import SECRET_PATTERN
from scripts.publish_download_page import active,files,wait,read_live,SITE,HOST

SERVICE='thinkgrow-offline-api'
BASE=f'/v2/projects/{PROJECT}/locations/{REGION}/services/'
STATE=ROOT/'cloud/offline-deployment-state.json'
ASSETS=('offline-register.html','offline-register.css','offline-register.js')
SAFE_ENV={'THINKGROW_ENV','GCLOUD_PROJECT','THINKGROW_PUBLIC_ORIGIN','FIREBASE_WEB_API_KEY',
          'THINKGROW_PRODUCTION_VERIFIED','THINKGROW_TEACHER_SIGNUP_MODE','THINKGROW_ADMIN_API_URL',
          'THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL','THINKGROW_SERVICE_URL'}


def receipt_reference(secret, version, key_id):
    """Resolve an explicitly supplied receipt Secret name/version/key id."""
    if (not isinstance(secret, str) or not secret or not re.fullmatch(r'\d+', str(version))
            or not isinstance(key_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', key_id)):
        raise RuntimeError('Receipt secret name, numeric version and key id are required')
    name=secret.rstrip('/').split('/')[-1]
    expected=f'projects/{PROJECT}/secrets/{name}'
    if secret.startswith('projects/') and secret!=expected:
        raise RuntimeError('Receipt secret must belong to the offline project')
    return expected, key_id, str(version)


def existing_receipt(service):
    """Return the deployed receipt (secret, key_id, version), or None if not configured.

    A half-configured or literal-valued receipt key is refused rather than carried.
    """
    env={e['name']:e for e in service['template']['containers'][0].get('env',[])}
    key=env.get('THINKGROW_OFFLINE_RECEIPT_KEY');key_id=env.get('THINKGROW_OFFLINE_RECEIPT_KEY_ID')
    if not key and not key_id:return None
    ref=(key or {}).get('valueSource',{}).get('secretKeyRef') or {}
    if not key_id or not ref.get('secret') or not ref.get('version'):
        raise RuntimeError('Deployed receipt key is incomplete; pass --receipt-* explicitly')
    secret=ref['secret'] if ref['secret'].startswith('projects/') else f"projects/{PROJECT}/secrets/{ref['secret']}"
    return receipt_reference(secret,ref['version'],key_id.get('value'))


def reuse_issuer(policy, state):
    key_id=state.get('credential_key_id','')
    if (not state.get('verified') or not state.get('secret_version')
            or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',key_id)
            or key_id not in policy.get('credential_signing_key_ids',[])):
        raise RuntimeError('Verified deployment issuer required')
    public=policy.get('credential_keys',{}).get(key_id,'')
    raw=base64.b64decode(public,validate=True)
    if len(raw)!=32:raise RuntimeError('Invalid pinned public key')
    return {'key_id':key_id,'public_key':public,'fingerprint':hashlib.sha256(raw).hexdigest()}


def save(state):
    STATE.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')


def archive_source():
    entries={p.relative_to(ROOT).as_posix():p.read_bytes() for p in (ROOT/'cloud').glob('*.py') if not p.is_symlink() and not p.name.startswith('.')}
    for name in ('cloud/Dockerfile.offline','cloud/requirements-offline.txt'):
        entries[name]=(ROOT/name).read_bytes()
    entries['.dockerignore']=b'**\n!cloud/\n!cloud/*.py\n!cloud/requirements-offline.txt\n!cloud/Dockerfile.offline\n'
    if any(SECRET_PATTERN.search(data) for data in entries.values()):raise RuntimeError('Possible credential in source')
    output=io.BytesIO()
    with gzip.GzipFile(fileobj=output,mode='wb',mtime=0) as compressed:
        with tarfile.open(fileobj=compressed,mode='w') as tar:
            for name,data in sorted(entries.items()):
                info=tarfile.TarInfo(name);info.size=len(data);info.mode=0o644;info.mtime=0
                tar.addfile(info,io.BytesIO(data))
    return output.getvalue(),len(entries)


def source_environment(main):
    if main['template'].get('serviceAccount')!=RUNTIME:raise RuntimeError('Unexpected main runtime identity')
    env=main['template']['containers'][0].get('env',[])
    values={e['name']:e.get('value') for e in env}
    if values.get('THINKGROW_SERVICE_STATE')!='active' or values.get('THINKGROW_PRODUCTION_VERIFIED')!='1':
        raise RuntimeError('Main service must already be active and verified')
    selected=[copy.deepcopy(e) for e in env if e['name'] in SAFE_ENV]
    for item in env:
        if item['name']=='THINKGROW_SECRET_MASTER_KEY':
            if not item.get('valueSource',{}).get('secretKeyRef'):raise RuntimeError('Master key must remain a secret reference')
            selected.append(copy.deepcopy(item))
    return selected


def rollout_environment(client,main,update=False):
    if not update:return source_environment(main)
    dedicated=client.request('run.googleapis.com',BASE+SERVICE)
    if dedicated.get('labels',{}).get('managed-by')!='thinkgrow-offline-device':
        raise RuntimeError('Dedicated service ownership mismatch')
    return source_environment(dedicated)


def public_get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'Cache-Control':'no-cache'}),timeout=30) as r:
        return json.loads(r.read(262144))


def await_capability(url, metadata, attempts=12, receipt_key_id=None):
    for attempt in range(attempts):
        try:
            value = public_get(url)
            if (value.get("registration_enabled") and value.get("credential_keys", {}).get(metadata["key_id"]) == metadata["public_key"]
                    and (receipt_key_id is None or receipt_key_id in value.get("online_receipt_keys", {}))):
                return value
        except (urllib.error.URLError, ValueError):
            pass
        if attempt + 1 < attempts: time.sleep(3)
    raise RuntimeError("Registration route or pinned issuer not verified")


def main_fingerprint(service):
    return hashlib.sha256(json.dumps({k:service.get(k) for k in ("template", "traffic", "latestReadyRevision")}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def checked_update_anchor(state,service,expected_revision=None):
    current=main_fingerprint(service)
    if expected_revision is not None and current_traffic_revision(service)!=expected_revision:
        raise RuntimeError('Main API differs from the explicitly pinned revision')
    if state.get('main_config_sha256')!=current and not expected_revision:
        raise RuntimeError('Main API changed since bootstrap; pin the reviewed current revision for an update')
    return current


def assert_main(client,before):
    current=client.request('run.googleapis.com',BASE+'think-grow-api')
    if current.get('latestReadyRevision')!=before.get('latestReadyRevision') or current['template']!=before['template'] or current.get('traffic')!=before.get('traffic'):
        raise RuntimeError('Main API changed during rollout; stop for review')


def publish_hosting(client,state,update=False):
    before=active(client);source_files=files(client,before['name']);original=read_live('/')
    version=wait(client,client.request(HOST,'/v1beta1/'+SITE+'/versions:clone','POST',{'sourceVersion':before['name'],'finalize':False}))
    name=version.get('name') or version['version']['name']
    config=copy.deepcopy(before['config'])
    expected={'glob':'/api/offline/**','run':{'serviceId':SERVICE,'region':REGION}}
    routes=[r for r in config.get('rewrites',[]) if r.get('glob')=='/api/offline/**']
    if routes:
        if not update or routes != [expected]: raise RuntimeError('Unexpected existing offline route')
    elif update: raise RuntimeError('Offline route missing during update')
    else: config.setdefault('rewrites',[]).insert(0,expected)
    client.request(HOST,'/v1beta1/'+name+'?updateMask=config','PATCH',{'config':config})
    assets={'/'+p:(ROOT/'cloud/site'/p).read_bytes() for p in ASSETS}
    zipped={p:gzip.compress(data,mtime=0) for p,data in assets.items()}
    hashes={p:hashlib.sha256(data).hexdigest() for p,data in zipped.items()}
    populated=client.request(HOST,'/v1beta1/'+name+':populateFiles','POST',{'files':hashes})
    upload=urllib.parse.urlsplit(populated['uploadUrl'])
    if upload.scheme!='https' or upload.hostname!='upload-firebasehosting.googleapis.com':raise RuntimeError('Unexpected hosting upload destination')
    by_hash={hashes[p]:data for p,data in zipped.items()}
    for digest in populated.get('uploadRequiredHashes',[]):
        if digest not in by_hash:raise RuntimeError('Unexpected upload requested')
        client.request(upload.hostname,upload.path.rstrip('/')+'/'+digest,'POST',raw=by_hash[digest],content_type='application/octet-stream')
    if files(client,name)!={**source_files,**hashes}:raise RuntimeError('Unexpected hosting file changes')
    updated=client.request(HOST,'/v1beta1/'+name)
    if updated.get('config')!=config:raise RuntimeError('Hosting config verification failed')
    client.request(HOST,'/v1beta1/'+name+'?updateMask=status','PATCH',{'status':'FINALIZED'})
    if active(client)['name']!=before['name'] or read_live('/')!=original:raise RuntimeError('Concurrent hosting change; no release created')
    release=client.request(HOST,'/v1beta1/'+SITE+'/releases?'+urllib.parse.urlencode({'versionName':name}),'POST',{'message':'Isolated offline device registration; no application binaries'})
    state.update(hosting_version=name,hosting_release=release['name'],previous_hosting_version=before['name']);save(state)
    for path,data in assets.items():
        if read_live(path)!=data:raise RuntimeError('Hosted registration asset mismatch')
    if read_live('/')!=original:raise RuntimeError('Homepage unexpectedly changed')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply',action='store_true');p.add_argument('--update',action='store_true');p.add_argument('--issuer-tool',type=Path)
    p.add_argument('--issuer-store',type=Path);p.add_argument('--native-policy',type=Path,required=True)
    p.add_argument('--reuse-configured-issuer',action='store_true',help='Update using the verified existing Secret Manager reference and pinned public metadata')
    p.add_argument('--expected-main-revision',help='Exact reviewed active main revision when updating after an independently verified main deployment')
    p.add_argument('--receipt-secret',help='Secret Manager secret name for the online receipt signing seed; never created by this script')
    p.add_argument('--receipt-secret-version',help='Enabled Secret Manager version for the online receipt signing seed')
    p.add_argument('--receipt-key-id',help='Receipt signing key id pinned in the app policy; never inferred from the secret name')
    args=p.parse_args()
    if any([args.receipt_secret,args.receipt_secret_version,args.receipt_key_id]) and not all(
            [args.receipt_secret,args.receipt_secret_version,args.receipt_key_id]):
        p.error('Receipt secret name, version, and key id must be provided together')
    receipt_secret=receipt_key_id=receipt_version=None
    if args.receipt_secret:
        receipt_secret,receipt_key_id,receipt_version=receipt_reference(
            args.receipt_secret,args.receipt_secret_version,args.receipt_key_id)
    policy=json.loads(args.native_policy.read_text(encoding='utf-8'))
    if args.reuse_configured_issuer:
        if not args.update or args.issuer_tool or args.issuer_store:p.error('Issuer reuse requires --update and no private issuer files')
        metadata=reuse_issuer(policy,json.loads(STATE.read_text(encoding='utf-8')))
    else:
        if not args.issuer_tool or not args.issuer_store:p.error('Bootstrap requires --issuer-tool and --issuer-store')
        module=importlib.util.spec_from_file_location('operator_credential_issuer',args.issuer_tool)
        issuer=importlib.util.module_from_spec(module);module.loader.exec_module(issuer)
        record=issuer.load(args.issuer_store);metadata=issuer.public(record)
    if policy['credential_keys'].get(metadata['key_id'])!=metadata['public_key']:raise RuntimeError('Pinned native issuer mismatch')
    secret='thinkgrow-'+metadata['key_id'];secret_name=f'projects/{PROJECT}/secrets/{secret}'
    client=Client();main_service=client.request('run.googleapis.com',BASE+'think-grow-api');env=rollout_environment(client,main_service,args.update)
    receipt_carried=False
    if args.update and not receipt_secret:
        # Each rollout rebuilds the environment; keep the deployed receipt key
        # instead of silently dropping it and breaking submission receipts.
        carried=existing_receipt(client.request('run.googleapis.com',BASE+SERVICE))
        if carried:receipt_secret,receipt_key_id,receipt_version=carried;receipt_carried=True
    content,count=archive_source();source_hash=hashlib.sha256(content).hexdigest()
    plan={'project':PROJECT,'service':SERVICE,'region':REGION,'main_api_revision_preserved':main_service.get('latestReadyRevision'),
          'source_sha256':source_hash,'source_files':count,'source_bytes':len(content),'credential_key_id':metadata['key_id'],
          'public_fingerprint':metadata['fingerprint'],'secret':secret_name,'hosting_files':list(ASSETS),'hosting_rewrite':'/api/offline/**',
          'max_instances':1,'min_instances':0,'application_files_published':False}
    if receipt_secret:
        plan.update(receipt_key_id=receipt_key_id,receipt_secret=receipt_secret,receipt_secret_version=receipt_version,receipt_carried_from_service=receipt_carried)
    if not args.apply:print(json.dumps(plan));return
    state=json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
    if args.update and state.get('hosting_release') and state.get('verified'):
        checked_update_anchor(state,main_service,args.expected_main_revision)
        dedicated=client.request('run.googleapis.com',BASE+SERVICE)
        if dedicated.get('latestReadyRevision') != state.get('revision'): raise RuntimeError('Dedicated API changed outside this rollout')
        previous={k:state.get(k) for k in ('source_sha256','build_id','image','revision','hosting_version','hosting_release','verified','main_config_sha256')}
        state={'source_sha256':source_hash,'secret_version':state['secret_version'],'previous_releases':state.get('previous_releases',[])+[previous],'update':True}
    if state.get('hosting_release'):
        await_capability('https://'+PROJECT+'.web.app/api/offline/v1/devices/capabilities', metadata, receipt_key_id=receipt_key_id)
        if state.get('main_config_sha256') != main_fingerprint(main_service): raise RuntimeError('Main API changed since bootstrap')
        catalog=public_get('https://'+PROJECT+'.web.app/downloads/catalog.json')
        if catalog.get('publication_approved') is not False or catalog.get('releases') != []: raise RuntimeError('Unexpected public application files')
        state['verified']=True;save(state)
        print(json.dumps({k:state.get(k) for k in ('service','uri','revision','hosting_version','credential_key_id','verified','application_files_published')}));return
    if state and state.get('source_sha256')!=source_hash:raise RuntimeError('Source changed since rollout began; review recorded build before resuming')
    if state.get('main_config_sha256', main_fingerprint(main_service)) != main_fingerprint(main_service): raise RuntimeError('Main API changed since bootstrap')
    state.update(plan,main_config_sha256=main_fingerprint(main_service));save(state)
    existing_secret=client.optional('secretmanager.googleapis.com','/v1/'+secret_name)
    if args.reuse_configured_issuer and not existing_secret:raise RuntimeError('Existing deployment secret not found')
    label={'purpose':'offline-credential','public-fingerprint':metadata['fingerprint'][:63]}
    if existing_secret:
        if any(existing_secret.get('labels',{}).get(k)!=v for k,v in label.items()):raise RuntimeError('Existing secret is not the prepared issuer')
    else:client.request('secretmanager.googleapis.com',f'/v1/projects/{PROJECT}/secrets?secretId={secret}','POST',{'replication':{'automatic':{}},'labels':label})
    if not state.get('secret_version'):
        versions=client.request('secretmanager.googleapis.com','/v1/'+secret_name+'/versions?pageSize=1')
        live=next((v for v in versions.get('versions',[]) if v.get('state')=='ENABLED'),None)
        if live:state['secret_version']=live['name'].split('/')[-1]
        else:
            # The private seed is transferred only over authenticated TLS to Secret Manager.
            result=client.request('secretmanager.googleapis.com','/v1/'+secret_name+':addVersion','POST',{'payload':{'data':base64.b64encode(record['seed'].encode('ascii')).decode('ascii')}})
            state['secret_version']=result['name'].split('/')[-1]
        save(state)
    bind(client,'secretmanager.googleapis.com','/v1/'+secret_name,'roles/secretmanager.secretAccessor','serviceAccount:'+RUNTIME,'GET')
    image=f'{REGION}-docker.pkg.dev/{PROJECT}/thinkgrowing/offline-api:{source_hash[:16]}'
    if not state.get('build_id'):
        obj='offline-device-sources/'+source_hash+'.tar.gz'
        try:
            client.request('storage.googleapis.com',f'/upload/storage/v1/b/{PROJECT}-builds/o?uploadType=media&ifGenerationMatch=0&name='+urllib.parse.quote(obj,safe=''),'POST',raw=content,content_type='application/gzip')
        except CloudError as error:
            if error.status not in {409,412}:raise
            existing=client.request('storage.googleapis.com',f'/storage/v1/b/{PROJECT}-builds/o/'+urllib.parse.quote(obj,safe=''))
            if int(existing.get('size',-1))!=len(content) or existing.get('md5Hash')!=base64.b64encode(hashlib.md5(content).digest()).decode('ascii'):raise RuntimeError('Existing build object mismatch')
        op=client.request('cloudbuild.googleapis.com',f'/v1/projects/{PROJECT}/locations/{REGION}/builds','POST',{
            'source':{'storageSource':{'bucket':PROJECT+'-builds','object':obj}},
            'steps':[{'name':'gcr.io/cloud-builders/docker','args':['build','-f','cloud/Dockerfile.offline','-t',image,'.']}],
            'images':[image],'serviceAccount':f'projects/{PROJECT}/serviceAccounts/{BUILDER}',
            'options':{'logging':'CLOUD_LOGGING_ONLY'},'timeout':'1200s'})
        state['build_id']=op.get('metadata',{}).get('build',{}).get('id');state['build_operation']=op['name'];save(state)
        print('Dedicated registration build started',flush=True)
    deadline=time.monotonic()+1500
    while True:
        if state.get('build_id'):build=client.request('cloudbuild.googleapis.com',f'/v1/projects/{PROJECT}/locations/{REGION}/builds/'+state['build_id'])
        else:
            op=client.request('cloudbuild.googleapis.com','/v1/'+state['build_operation']);build=op.get('metadata',{}).get('build',{})
            if build.get('id'):state['build_id']=build['id'];save(state)
        if build.get('status')=='SUCCESS':break
        if build.get('status') not in {None,'QUEUED','WORKING','PENDING','STATUS_UNKNOWN'}:raise RuntimeError('Dedicated build failed: '+build.get('status','unknown'))
        if time.monotonic()>deadline:raise RuntimeError('Build still running; resume same command')
        time.sleep(3)
    built=build.get('results',{}).get('images',[])
    if not built or not built[0].get('digest'):raise RuntimeError('Missing immutable image digest')
    state['image']=image.split(':')[0]+'@'+built[0]['digest'];save(state)
    env.extend([{'name':'THINKGROW_SERVICE_STATE','value':'active'},{'name':'THINKGROW_OFFLINE_ENROLLMENT_ENABLED','value':'true'},
                {'name':'THINKGROW_OFFLINE_CREDENTIAL_KEY_ID','value':metadata['key_id']},
                {'name':'THINKGROW_OFFLINE_CREDENTIAL_KEY','valueSource':{'secretKeyRef':{'secret':secret_name,'version':state['secret_version']}}}])
    if receipt_secret:
        env[:]=[e for e in env if e['name'] not in {'THINKGROW_OFFLINE_RECEIPT_KEY','THINKGROW_OFFLINE_RECEIPT_KEY_ID'}]
        env.extend([{'name':'THINKGROW_OFFLINE_RECEIPT_KEY_ID','value':receipt_key_id},
                    {'name':'THINKGROW_OFFLINE_RECEIPT_KEY','valueSource':{'secretKeyRef':{'secret':receipt_secret,'version':receipt_version}}}])
    existing=client.optional('run.googleapis.com',BASE+SERVICE)
    body={'description':'ThinkGrow isolated offline device registration','labels':{'managed-by':'thinkgrow-offline-device'},'ingress':'INGRESS_TRAFFIC_ALL',
          'scaling':{'minInstanceCount':0,'maxInstanceCount':1},'template':{'serviceAccount':RUNTIME,'timeout':'60s','maxInstanceRequestConcurrency':40,
          'containers':[{'image':state['image'],'ports':[{'containerPort':8080}],'env':env,
                         'resources':{'limits':{'cpu':'1','memory':'512Mi'},'cpuIdle':True},
                         'startupProbe':{'httpGet':{'path':'/health','port':8080},'periodSeconds':3,'failureThreshold':30}}]}}
    if existing:
        if existing.get('labels',{}).get('managed-by')!='thinkgrow-offline-device':raise RuntimeError('Dedicated service name already in use')
        op=client.request('run.googleapis.com',BASE+SERVICE+'?updateMask=description,labels,ingress,scaling,template','PATCH',body)
    else:op=client.request('run.googleapis.com',BASE.rstrip('/')+'?serviceId='+SERVICE,'POST',body)
    state['deploy_operation']=op['name'];save(state);client.wait('run.googleapis.com',op['name'],'v2')
    bind(client,'run.googleapis.com',BASE+SERVICE,'roles/run.invoker','allUsers','GET')
    service=client.request('run.googleapis.com',BASE+SERVICE);state['uri']=service['uri'];state['revision']=service.get('latestReadyRevision');save(state)
    await_capability(service['uri']+'/api/offline/v1/devices/capabilities', metadata, receipt_key_id=receipt_key_id)
    assert_main(client,main_service)
    publish_hosting(client,state,update=state.get("update",False))
    await_capability('https://'+PROJECT+'.web.app/api/offline/v1/devices/capabilities', metadata, receipt_key_id=receipt_key_id)
    catalog=public_get('https://'+PROJECT+'.web.app/downloads/catalog.json')
    if catalog.get('publication_approved') is not False or catalog.get('releases')!=[]:raise RuntimeError('Unexpected public application files')
    assert_main(client,main_service)
    state['verified']=True;save(state);print(json.dumps({k:state.get(k) for k in ('service','uri','revision','hosting_version','credential_key_id','public_fingerprint','verified','application_files_published')}))


if __name__=='__main__':main()
