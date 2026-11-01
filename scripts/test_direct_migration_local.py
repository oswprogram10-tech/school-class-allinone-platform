"""Launch only isolated demo emulators and the synthetic migration test suite."""
import os
import json
import socket
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.firebase_local import development_environment, firebase_cli, check, require_ports_available
from cloud.config import EMULATOR_HOSTS


if __name__=='__main__':
    env=development_environment()
    check(env,runtime=True)
    config=json.loads((ROOT/'cloud/firebase.json').read_text(encoding='utf-8'))
    ports={}
    for name in ('auth','firestore','storage','hub','logging','websocket'):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));ports[name]=sock.getsockname()[1]
    for name in ('auth','firestore','storage','hub','logging'):
        config['emulators'][name]['port']=ports[name]
    config['emulators']['firestore']['websocketPort']=ports['websocket']
    config.pop('hosting',None)
    config['firestore']['rules']=str(ROOT/'cloud/firestore.rules')
    config['firestore']['indexes']=str(ROOT/'cloud/firestore.indexes.json')
    config['storage']['rules']=str(ROOT/'cloud/storage.rules')
    directory=ROOT/'tmp'/'direct-migration-emulator'
    directory.mkdir(parents=True,exist_ok=True)
    config_path=directory/'firebase.json'
    config_path.write_text(json.dumps(config),encoding='utf-8')
    env.update(GCLOUD_PROJECT='demo-think-grow-migration',GOOGLE_CLOUD_PROJECT='demo-think-grow-migration')
    for name,kind in [('FIREBASE_AUTH_EMULATOR_HOST','auth'),('FIRESTORE_EMULATOR_HOST','firestore'),('FIREBASE_STORAGE_EMULATOR_HOST','storage')]:
        env[name]='127.0.0.1:'+str(ports[kind])
    env['STORAGE_EMULATOR_HOST']='http://'+env['FIREBASE_STORAGE_EMULATOR_HOST']
    env['PYTHONPATH']=str(ROOT)
    command=subprocess.list2cmdline([sys.executable,'-B','-m','unittest','discover','-s','tests','-p','test_direct_migration.py','-v'])
    raise SystemExit(subprocess.call(firebase_cli()+['emulators:exec','--config',str(config_path),
        '--project','demo-think-grow-migration','--only','auth,firestore,storage','--non-interactive',command],cwd=ROOT,env=env))
