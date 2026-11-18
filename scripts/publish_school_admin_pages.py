"""Publish only the three school-admin pages, preserving all other Hosting content.

The home page link to these pages is not published here: the branch home page is a
separate redesign. School administrators open /school-admin.html directly.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.publish_download_page import Client,HOST,SITE,active,files,wait,read_live

ASSETS=('school-admin.html','school-admin.css','school-admin.js')
REPORT=ROOT/'docs/school-admin-pages-hosting-release-2026-11-04.json'

def publish_pages(names,report_path,message,publish,entry_page,entry_refs):
    """Clone the live teacher Hosting version and add only the named cloud/site files."""
    assets={'/'+name:(ROOT/'cloud/site'/name).read_bytes() for name in names}
    page=assets[entry_page]
    if any(ref not in page for ref in entry_refs):raise RuntimeError('Missing page entry')
    publish_assets(assets,report_path,message,publish)

def publish_assets(assets,report_path,message,publish,client=None,before=None,require_present=False,removed=()):
    """Clone the live Hosting version and replace or add only the given path->bytes assets."""
    client=client or Client();before=before or active(client)
    source_files=files(client,before['name'])
    if require_present and any(path not in source_files for path in assets):
        raise RuntimeError('Expected Hosting path is missing from the live version')
    if removed and any(path not in source_files for path in removed):
        raise RuntimeError('Removed Hosting path is missing from the live version')
    report={'source_version':before['name'],'paths':sorted(assets),'files_published':False,
            'paths_already_present':sorted(path for path in assets if path in source_files)}
    if removed:report['removed_paths']=sorted(removed)
    if not publish:print(json.dumps(report));return
    body={'sourceVersion':before['name'],'finalize':False}
    if removed:body['exclude']={'regexes':['^'+re.escape(path)+'$' for path in sorted(removed)]}
    version=wait(client,client.request(HOST,'/v1beta1/'+SITE+'/versions:clone','POST',body))
    name=version.get('name') or version.get('version',{}).get('name')
    if not name or not name.startswith(SITE+'/versions/'):raise RuntimeError('Unexpected cloned version')
    if client.request(HOST,'/v1beta1/'+name).get('config')!=before.get('config'):
        raise RuntimeError('Hosting configuration changed')
    zipped={path:gzip.compress(data,mtime=0) for path,data in assets.items()}
    hashes={path:hashlib.sha256(data).hexdigest() for path,data in zipped.items()}
    populated=client.request(HOST,'/v1beta1/'+name+':populateFiles','POST',{'files':hashes})
    upload=urllib.parse.urlsplit(populated.get('uploadUrl',''))
    if upload.scheme!='https' or upload.hostname!='upload-firebasehosting.googleapis.com':
        raise RuntimeError('Unexpected upload destination')
    by_hash={hashes[path]:data for path,data in zipped.items()}
    for digest in populated.get('uploadRequiredHashes',[]):
        if digest not in by_hash:raise RuntimeError('Unexpected upload hash')
        client.request(upload.hostname,upload.path.rstrip('/')+'/'+digest,'POST',
                       raw=by_hash[digest],content_type='application/octet-stream')
    expected={**{p:h for p,h in source_files.items() if p not in removed},**hashes} if removed else {**source_files,**hashes}
    if files(client,name)!=expected:raise RuntimeError('Unrelated Hosting file changed')
    client.request(HOST,'/v1beta1/'+name+'?updateMask=status','PATCH',{'status':'FINALIZED'})
    if active(client)['name']!=before['name']:raise RuntimeError('Concurrent release; publication cancelled')
    release=client.request(HOST,'/v1beta1/'+SITE+'/releases?'+urllib.parse.urlencode({'versionName':name}),
                           'POST',{'message':message})
    mismatches=[]
    for path,data in assets.items():
        for attempt in range(5):
            if read_live(urllib.parse.quote(path))==data:break
            time.sleep(2)
        else:mismatches.append(path)
    still_served=[]
    for path in sorted(removed):
        for attempt in range(5):
            try:read_live(urllib.parse.quote(path))
            except urllib.error.HTTPError as error:
                if error.code==404:break
            time.sleep(2)
        else:still_served.append(path)
    report.update(version=name,release=release['name'],files_published=True,verified=not mismatches,
                  mismatches=mismatches,config_preserved=True,unrelated_files_preserved=True,
                  sha256={path:hashlib.sha256(data).hexdigest() for path,data in assets.items()})
    if removed:report.update(removed_verified=not still_served,removed_still_served=still_served)
    report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report))
    if mismatches:raise RuntimeError('Published bytes differ from verified source')
    if still_served:raise RuntimeError('Removed paths are still served: '+', '.join(still_served))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true');args=parser.parse_args()
    publish_pages(ASSETS,REPORT,'School administrator login and dashboard pages',args.publish,
                  '/school-admin.html',(b'/school-admin.js',b'/school-admin.css'))

if __name__=='__main__':main()
