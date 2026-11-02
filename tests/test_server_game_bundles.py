"""Actual isolated Node processes launched from separately built, signed test bundles."""
import json
from contextlib import ExitStack
from pathlib import Path
import secrets
import tempfile
import unittest
import urllib.request
import urllib.error
import zipfile
from unittest.mock import patch

from scripts.build_server_game_bundle import candidate
from 서버.game_installer import install_module
from 서버.game_artifact_runtime import installed_runtime_path
from packages.contracts.checker import check_module, ModuleCheckError
from 서버.game_crypto import create_package_signature, ed25519_publickey
from 서버.game_registry import GameRegistry
from 서버.game_runtime import GameRuntime, RuntimeErrorResponse
from 서버.game_checkpoints import GameCheckpointStore

ROOT=Path(__file__).resolve().parents[1]
SCOPE={'teacher_id':'synthetic-bundle-teacher','class_id':'synthetic-bundle-class'}

class ServerGameBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix='thinkgrow-game-bundles-')
        cls.addClassCleanup(cls.temp.cleanup)
        cls.directory=Path(cls.temp.name)
        cls.packages={}
        for game in ('alley8','donut','pico','edu-runner-3d','eduworld-3d'):
            output=cls.directory/'candidates'/game
            candidate(game,'1.0.0-g4.test',output)
            cls.packages[game]=output

    def exercise(self,game):
        with tempfile.TemporaryDirectory(prefix='thinkgrow-bundle-run-') as directory, ExitStack() as cleanup:
            directory=Path(directory)
            install=directory/'installed'/game
            install.mkdir(parents=True)
            with zipfile.ZipFile(self.packages[game]/'artifacts/windows-server.zip') as archive:
                for info in archive.infolist():
                    target=install/info.filename
                    self.assertTrue(target.resolve().is_relative_to(install.resolve()))
                archive.extractall(install)
            seed=secrets.token_bytes(32)
            trust={'ephemeral-bundle-test':ed25519_publickey(seed).hex()}
            create_package_signature(install,seed,'ephemeral-bundle-test')
            registry=GameRegistry(ROOT,installed_modules_dir=directory/'installed',load_builtins=False,trusted_keys=trust)
            self.assertEqual(list(registry.keys()),[game])
            self.assertTrue(8100<=registry[game].port<=8900)
            store=GameCheckpointStore(directory/'checkpoints.sqlite3')
            def runtime():
                item=GameRuntime(ROOT,'synthetic-platform-secret-not-sent',lambda:{},lambda:'https',lambda:None,
                    registry=registry,checkpoint_store=store,data_root=directory/'data',checkpoint_interval=60)
                cleanup.callback(item.close)
                return item
            first=runtime()
            with patch('서버.game_runtime.subprocess.Popen',wraps=__import__('subprocess').Popen) as popen:
                status=first.start(game,SCOPE)
                env=popen.call_args.kwargs['env']
                self.assertNotIn('CLASSROOM_AUTH_SECRET',env)
                self.assertNotIn('CLASSROOM_TLS_KEY',env)
                self.assertTrue(Path(env['CLASSROOM_GAME_DATA_DIR']).resolve().is_relative_to((directory/'data').resolve()))
            self.assertEqual(status['phase'],'healthy')
            self.assertEqual(first.upstream_protocol(game),'http')
            port=registry[game].port
            request=urllib.request.Request(f'http://127.0.0.1:{port}/api/health')
            with self.assertRaises(urllib.error.HTTPError) as denied:urllib.request.urlopen(request)
            self.assertEqual(denied.exception.code,401 if game=='eduworld-3d' else 403)
            # A valid app delegation still works when the app terminates HTTPS and
            # this private, per-instance-authenticated module uses loopback HTTP.
            teacher=registry[game].teacher or '/'
            request=urllib.request.Request(f'http://127.0.0.1:{port}'+teacher,
                headers={'Origin':'https://school.example.test','Host':'school.example.test',
                         'X-Classroom-Proxy':first.ticket(game,'teacher','GET',teacher,**({'actor':{'id':SCOPE['teacher_id'],'role':'teacher'}} if game=='eduworld-3d' else {}))})
            with urllib.request.urlopen(request) as response:self.assertEqual(response.status,200)
            state=first._checkpoint_request(game,'snapshot')
            if game=='pico':state['sessionState']['groups']['1']['currentStage']=7
            elif game=='alley8':state['roomCode']='BUNDLE_SYNTHETIC'
            elif game=='donut':state['rooms']['BUNDLE_SYNTHETIC']={'round':7}
            elif game=='eduworld-3d':state['classes'][SCOPE['class_id']]['test_marker']='BUNDLE_SYNTHETIC'
            else:state['rooms']=[['BUNDLE_SYNTHETIC',{'id':'BUNDLE_SYNTHETIC','players':[]}]]
            first._checkpoint_request(game,'restore',state)
            first.checkpoint(game)
            child=first.states[game]['proc'];child.kill();child.wait(timeout=5)
            first.close()
            second=runtime();second.start(game,SCOPE)
            restored=second._checkpoint_request(game,'snapshot')
            if game=='pico':self.assertEqual(restored['sessionState']['groups']['1']['currentStage'],7)
            elif game=='alley8':self.assertEqual(restored['roomCode'],'BUNDLE_SYNTHETIC')
            elif game=='donut':self.assertEqual(restored['rooms']['BUNDLE_SYNTHETIC']['round'],7)
            elif game=='eduworld-3d':self.assertEqual(restored['classes'][SCOPE['class_id']]['test_marker'],'BUNDLE_SYNTHETIC')
            else:self.assertEqual(restored['rooms'][0][0],'BUNDLE_SYNTHETIC')
            second.close()

    def test_eduworld_bundle_runs_and_restores_without_source_models(self):self.exercise('eduworld-3d')

    def test_alley_bundle_runs_and_restores_without_repository_engine_paths(self):self.exercise('alley8')
    def test_donut_bundle_runs_and_restores_without_repository_engine_paths(self):self.exercise('donut')
    def test_pico_bundle_runs_and_restores_without_repository_engine_paths(self):self.exercise('pico')
    def test_runner_bundle_runs_with_only_its_runtime_dependencies(self):self.exercise('edu-runner-3d')

    def test_signed_g1_release_installs_and_runs_from_verified_runtime_sidecar(self):
        package=self.packages['eduworld-3d']
        seed=secrets.token_bytes(32)
        key_id='ephemeral-g1-host-integration'
        trust={key_id:ed25519_publickey(seed).hex()}
        create_package_signature(package,seed,key_id)
        with tempfile.TemporaryDirectory(prefix='thinkgrow-g1-host-install-') as directory, ExitStack() as cleanup:
            directory=Path(directory)
            installed_dir=directory/'installed_modules'
            registry=GameRegistry(ROOT,installed_modules_dir=installed_dir,load_builtins=False,trusted_keys=trust)
            result=install_module(package,project_root=directory,installed_dir=installed_dir,trusted_keys=trust)
            self.assertEqual(result['module_id'],'eduworld-3d')
            registry.reload()
            desc=registry['eduworld-3d']
            runtime_dir=installed_runtime_path(installed_dir,desc.manifest)
            self.assertEqual(desc.entry_file,'server-entry.js')
            self.assertEqual(desc.runtime_dir,runtime_dir)
            self.assertTrue(runtime_dir.is_dir())
            self.assertFalse((desc.module_dir/desc.entry_file).exists())
            with zipfile.ZipFile(desc.module_dir/'artifacts/windows-server.zip') as archive:
                self.assertEqual((runtime_dir/desc.entry_file).read_bytes(),archive.read(desc.entry_file))
            runtime=GameRuntime(ROOT,'synthetic-host-secret',lambda:{},lambda:'https',lambda:None,
                registry=registry,checkpoint_store=GameCheckpointStore(directory/'checkpoints.sqlite3'),
                data_root=directory/'data',checkpoint_interval=60)
            cleanup.callback(runtime.close)
            status=runtime.start('eduworld-3d',SCOPE)
            self.assertEqual(status['phase'],'healthy')
            port=desc.port
            request=urllib.request.Request(f'http://127.0.0.1:{port}/api/health')
            with self.assertRaises(urllib.error.HTTPError) as denied:urllib.request.urlopen(request)
            self.assertEqual(denied.exception.code,401)
            teacher=desc.teacher
            request=urllib.request.Request(f'http://127.0.0.1:{port}'+teacher,
                headers={'Origin':'https://school.example.test','Host':'school.example.test',
                    'X-Classroom-Proxy':runtime.ticket('eduworld-3d','teacher','GET',teacher,
                        actor={'id':SCOPE['teacher_id'],'role':'teacher'})})
            with urllib.request.urlopen(request) as response:self.assertEqual(response.status,200)
            (runtime_dir/desc.entry_file).write_text('// modified after install',encoding='utf-8')
            with self.assertRaises(RuntimeErrorResponse):runtime.start('eduworld-3d',SCOPE)

    def cloud_exercise(self,game):
        import base64,os,socket,subprocess,time
        with tempfile.TemporaryDirectory(prefix='thinkgrow-cloud-entry-') as directory:
            directory=Path(directory)
            for name in ('windows-server.zip','cloud-source.zip'):
                with zipfile.ZipFile(self.packages[game]/'artifacts'/name) as archive:
                    for info in archive.infolist():self.assertTrue((directory/info.filename).resolve().is_relative_to(directory.resolve()))
                    archive.extractall(directory)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            run='synthetic-cloud-run-'+secrets.token_hex(8);class_id='synthetic-cloud-class'
            env={name:os.environ[name] for name in ('PATH','SYSTEMROOT','SystemRoot','TEMP','TMP') if name in os.environ}
            env.update(PORT=str(port),THINKGROW_RUN_ID=run,THINKGROW_CLASS_ID=class_id,THINKGROW_GAME_ID=game,
                       THINKGROW_TEST_BIND_HOST='127.0.0.1',THINKGROW_TEST_DATA_DIR=str(directory/'synthetic-data'))
            child=subprocess.Popen(['node','cloud-entry.js'],cwd=directory,env=env,stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            def request(path,body=None,context=None):
                headers={'Content-Type':'application/json'}
                if context is not None:headers['X-Thinkgrow-Context']=base64.urlsafe_b64encode(json.dumps(context).encode()).decode().rstrip('=')
                try:
                    with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}'+path,
                        data=json.dumps(body).encode() if body is not None else None,headers=headers),timeout=3) as response:
                        raw=response.read();return response.status,json.loads(raw) if 'application/json' in response.headers.get('Content-Type','') else raw
                except urllib.error.HTTPError as error:return error.code,None
            try:
                deadline=time.monotonic()+10
                while True:
                    if child.poll() is not None:self.fail(child.stderr.read().decode(errors='replace'))
                    try:
                        if request('/api/health')[0]==200:break
                    except OSError:pass
                    if time.monotonic()>deadline:self.fail('Cloud entry did not start')
                    time.sleep(.05)
                teacher=json.loads((directory/'runtime-manifest.json').read_text())['endpoints']['teacher'] if (directory/'runtime-manifest.json').exists() else {
                    'alley8':'/teacher/','donut':'/teacher.html','pico':'/dashboard','eduworld-3d':'/teacher.html'}[game]
                context={'game_id':game,'source_module_id':game,'class_id':class_id,'run_id':run,'role':'teacher','actor_id':'synthetic-raw-id','pseudonymous_actor_id':'actor-synthetic'}
                self.assertEqual(request(teacher,context=context)[0],503)
                control={'protocol':'thinkgrow.server-state/1','operation':'snapshot','run_id':run,'fence':1}
                status,snapshot=request('/__thinkgrow_runtime/state',control)
                self.assertEqual(status,200)
                self.assertEqual(request('/__thinkgrow_runtime/state',{**control,'operation':'restore','checkpoint':snapshot['checkpoint']})[0],200)
                self.assertEqual(request(teacher,context=context)[0],200)
                self.assertEqual(request(teacher,context={**context,'class_id':'foreign-class'})[0],403)
                self.assertEqual(request(teacher,context={**context,'run_id':'foreign-run'})[0],403)
                self.assertEqual(request(teacher,context={**context,'role':'student'})[0],403)
                self.assertEqual(request(teacher)[0],403)
                if game=='eduworld-3d':
                    bad=snapshot['checkpoint'];bad['classes']={'foreign-class':{}}
                    self.assertEqual(request('/__thinkgrow_runtime/state',{**control,'operation':'restore','checkpoint':bad})[0],503)
            finally:
                if child.poll() is None:child.terminate();child.wait(timeout=5)
                child.stderr.close()

    def test_eduworld_cloud_adapter_checks_scope_and_restore_readiness(self):self.cloud_exercise('eduworld-3d')

    def test_alley_cloud_adapter_checks_context_and_restore_readiness(self):self.cloud_exercise('alley8')
    def test_donut_cloud_adapter_checks_context_and_restore_readiness(self):self.cloud_exercise('donut')
    def test_pico_cloud_adapter_checks_context_and_restore_readiness(self):self.cloud_exercise('pico')

    def test_candidates_are_not_production_signed_and_existing_output_is_preserved(self):
        for game,output in self.packages.items():
            manifest=json.loads((output/'manifest.json').read_text(encoding='utf-8'))
            self.assertTrue(all(mode['availability']=='unverified' for mode in manifest['modes'].values()))
            before=(output/'artifacts/windows-server.zip').read_bytes()
            if game=='eduworld-3d':
                with zipfile.ZipFile(output/'artifacts/windows-server.zip') as archive:
                    self.assertIn('experiments/eduworld-3d-prototype/src/teacher.js',archive.namelist())
                    self.assertFalse(any(name.endswith('.glb') or '/assets/library/' in name for name in archive.namelist()))
                with zipfile.ZipFile(output/'artifacts/client.zip') as archive:
                    self.assertIn('student/vendor/THREE_LICENSE.txt',archive.namelist())
            with self.assertRaises(FileExistsError):candidate(game,'2.0.0',output)
            self.assertEqual(before,(output/'artifacts/windows-server.zip').read_bytes())
            with self.assertRaises(ModuleCheckError):check_module(output)

if __name__=='__main__':unittest.main()
