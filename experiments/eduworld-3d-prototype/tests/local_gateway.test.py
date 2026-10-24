"""Actual local gateway relay with synthetic identity only; no platform data store is opened."""
import argparse
import contextlib
import http.client
import importlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import urllib.error
import urllib.request

GAME = Path(__file__).resolve().parents[1]
REPO = GAME.parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(GAME / 'tools'))
from local_integration_patch import changes


def main(node):
    game_access = importlib.import_module('서버.game_access')
    runtime_module = importlib.import_module('서버.game_runtime')
    gateway_path = REPO / '서버/game_gateway.py'
    current_gateway = gateway_path.read_text(encoding='utf-8')
    if 'if key == "eduworld-3d":' in current_gateway:
        prepared = {}
        changed = current_gateway
    else:
        prepared = changes()
        changed = prepared["서버/game_gateway.py"][1]
    gateway = types.ModuleType('서버.eduworld_gateway_fixture')
    gateway.__package__ = '서버'
    exec(compile(changed, 'eduworld-local-gateway-fixture.py', 'exec'), gateway.__dict__)
    for name in ('서버/game_gateway.py', '서버/game_runtime.py', '서버/game_module.py'):
        source = prepared[name][1] if name in prepared else (REPO / name).read_text(encoding='utf-8')
        compile(source, '<prepared-local-patch>', 'exec')
    identities = {'teacher': {'id': 'fixture-teacher', 'role': 'teacher', 'name': '합성 교사'},
                  'one': {'id': 'fixture-one', 'role': 'student', 'name': '합성 1'},
                  'two': {'id': 'fixture-two', 'role': 'student', 'name': '합성 2'}}
    original_actor = game_access.actor
    game_access.actor = lambda handler: getattr(handler, 'synthetic_actor', None)
    scope = {'teacher_id': 'fixture-teacher', 'class_id': 'fixture-local-class'}
    token = secrets.token_hex(16)
    directory = Path(tempfile.mkdtemp(prefix='eduworld-test-local-', dir=REPO)).resolve()
    child = None
    server = None
    try:
        for port in range(8560, 8660):
            with socket.socket() as probe:
                try:
                    probe.bind(('127.0.0.1', port))
                    break
                except OSError:
                    pass
        env = dict(os.environ, CLASSROOM_GAME_SCOPE=json.dumps(scope), CLASSROOM_GAME_INSTANCE='fixture-local-instance',
                   CLASSROOM_INSTANCE_TOKEN=token, CLASSROOM_GAME_PORT=str(port), CLASSROOM_GAME_DATA_DIR=str(directory),
                   CLASSROOM_MANAGED_CHILD='1')
        env.pop('CLASSROOM_AUTH_SECRET', None)
        env.pop('THINKGROW_CLOUD_RUNTIME', None)
        child = subprocess.Popen([node, str(GAME / 'server.cjs')], cwd=GAME, env=env, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for _ in range(100):
            try:
                request = urllib.request.Request(f'http://127.0.0.1:{port}/api/health', headers={'X-Classroom-Internal-Token': token})
                with urllib.request.urlopen(request, timeout=.3) as response:
                    assert json.load(response)['instance'] == 'fixture-local-instance'
                break
            except (OSError, ValueError):
                if child.poll() is not None:
                    raise AssertionError(child.stderr.read().decode())
                time.sleep(.05)
        else:
            raise AssertionError('Local child did not become healthy')
        descriptor = types.SimpleNamespace(runtime_type='node_packaged', port=port, teacher='/teacher.html', studio='/teacher.html',
                                          permissions={'allowed_roles': ['teacher', 'student']}, transports=['http', 'sse'])
        class Runtime:
            registry = {'eduworld-3d': descriptor}
            states = {'eduworld-3d': {'proc': child, 'scope': scope, 'instance': 'fixture-local-instance', 'instance_token': token}}
            locks = {'eduworld-3d': threading.RLock()}
            def protocol(self): return 'https'  # public TLS does not require child TLS on loopback
            def client_context(self): raise AssertionError('Should not request a TLS context for this loopback child')
            def public_origin(self): return None
            def ticket(self, key, role, method, path):
                return runtime_module.proxy_ticket('synthetic-legacy-key', key, 'fixture-local-instance', scope, role, method, path)
        runtime = Runtime()
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def same_origin(self): return True
            def local_teacher(self): return False
            def set_session(self, role): raise AssertionError('No compatibility login should be created')
            def json_response(self, status, value):
                raw = json.dumps(value).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
            def handle_game(self):
                self.synthetic_actor = identities.get(self.headers.get('X-QA-Identity'))
                def authorize(key):
                    if not self.synthetic_actor or self.headers.get('X-QA-Class', scope['class_id']) != scope['class_id']:
                        raise runtime_module.RuntimeErrorResponse('Synthetic authorization rejected',403)
                    return self.synthetic_actor['role']
                if not gateway.relay(self, runtime, authorize): self.json_response(404,{})
            do_GET = handle_game
            do_POST = handle_game
        server = ThreadingHTTPServer(('127.0.0.1',0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True);thread.start()
        base = 'http://127.0.0.1:'+str(server.server_port)+'/play/eduworld-3d'
        def request(actor, path, data=None, **extra):
            headers={'X-QA-Identity':actor,'X-EduWorld-Request':'1',**extra}
            if data is not None: headers['Content-Type']='application/json'
            req=urllib.request.Request(base+path, data=None if data is None else json.dumps(data).encode(),headers=headers)
            try: response=urllib.request.urlopen(req,timeout=5)
            except urllib.error.HTTPError as error: response=error
            raw=response.read();status=response.status
            return status,json.loads(raw) if response.headers.get('Content-Type','').startswith('application/json') else raw.decode()
        assert request('teacher','/api/me')[1]['actor']['role']=='teacher'
        assert request('one','/api/me')[1]['actor']['role']=='student'
        assert request('two','/api/me')[0]==200
        assert request('one','/api/me',**{'X-QA-Class':'other'})[0]==403
        assert request('one','/teacher.html')[0]==403
        html=request('teacher','/teacher.html')[1];assert 'game-gateway.js' not in html and 'src/teacher.js' in html
        # Strict CSP and relative API URLs remain intact through the real local relay.
        assert request('teacher','/src/lessons.js')[0]==200
        lesson={'schema':1,'title':'합성 로컬 수학','subject':'math','seed':731204,'generatorVersion':'0.2.0',
                'landmarks':[{'id':'park','name':'공원','x':0,'z':-12},{'id':'library','name':'도서관','x':-18,'z':-14.4},{'id':'museum','name':'박물관','x':18,'z':-14.4}],
                'assets':[],'closures':[],'curriculum':{'grades':[5,6],'standardCode':'SYNTHETIC-ONLY','source':'https://www.ncic.re.kr/','reviewed':True,'notes':'합성 검증 전용'}}
        status,record=request('teacher','/api/lessons',lesson);assert status==200,record
        status,record=request('teacher','/api/lessons/'+record['id']+'/update',{'expectedVersion':1,'lesson':lesson});assert status==200,record
        status,published=request('teacher','/api/lessons/'+record['id']+'/publish',{'expectedVersion':2});assert status==200,published
        status,state=request('teacher','/api/start',{'classId':scope['class_id'],'lessonId':record['id'],'revisionId':published['revisions'][0]['id']});assert status==200,state
        run_id=state['run']['id']
        for name in ('one','two'): assert request(name,'/api/connect',{'tabId':'fixture-local-'+name})[0]==200
        nav=request('one','/api/state?classId='+scope['class_id'],**{'X-EduWorld-Tab':'fixture-local-one'})[1]
        runner=request('two','/api/state?classId='+scope['class_id'],**{'X-EduWorld-Tab':'fixture-local-two'})[1]
        assert 'task' in nav['run']['pair'] and 'task' not in runner['run']['pair']
        assert request('two','/api/control',{'classId':scope['class_id'],'runId':run_id,'action':'freeze'})[0]==403
        command={'classId':scope['class_id'],'runId':run_id,'round':0,'requestId':secrets.token_hex(12),'action':'work','work':nav['run']['pair']['task']['targetVoxels']}
        assert request('two','/api/command',command,**{'X-EduWorld-Tab':'fixture-local-two'})[0]==200
        command.update(action='submit',requestId=secrets.token_hex(12))
        assert request('two','/api/command',command,**{'X-EduWorld-Tab':'fixture-local-two'})[0]==200
        assert request('teacher','/api/state?classId='+scope['class_id'])[1]['run']['completedRounds']==1
        print(json.dumps({'test':'actual local Python gateway relay','teacher':1,'students':2,'checks':'identity, class isolation, private goals, POST editing, published run, server judgment','passed':True},ensure_ascii=False))
    finally:
        game_access.actor=original_actor
        if server: server.shutdown();server.server_close()
        if child:
            if child.stdin: child.stdin.close()
            try: child.wait(timeout=5)
            except subprocess.TimeoutExpired: child.terminate();child.wait(timeout=5)
        assert directory.parent==REPO.resolve() and directory.name.startswith('eduworld-test-local-')
        shutil.rmtree(directory)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--node',default=shutil.which('node'));args=parser.parse_args()
    if not args.node: raise SystemExit('Node.js is required')
    main(args.node)
