"""No real engine ports: lifecycle, reservations, API compatibility, class gates."""
import concurrent.futures
from contextlib import closing
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from 서버.game_runtime import GameRuntime, GameScopeStore, GAMES, RuntimeErrorResponse, proxy_ticket
from 서버.game_registry import GameRegistry
from 서버.game_gateway import resolve_route
from 서버 import game_access, essay_api, game_api
from 서버.essay_service import EssayService
from test_classroom_server import Handler, server

ROOT = Path(__file__).resolve().parents[1]

class GameRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.runtime = GameRuntime(ROOT, "synthetic-secret", lambda: {}, lambda: "http", lambda: None)

    def test_external_port_is_not_adopted_or_terminated(self):
        with patch.object(self.runtime, 'occupied', return_value=True), patch('서버.game_runtime.subprocess.Popen') as popen:
            self.assertEqual(self.runtime.status('pico')['phase'],'port_conflict')
            for operation in (self.runtime.start,self.runtime.stop):
                with self.assertRaises(RuntimeErrorResponse):operation('pico')
            popen.assert_not_called()

    def test_health_requires_exact_engine_and_instance(self):
        self.runtime.states['pico'].update(proc=Mock(poll=Mock(return_value=None)),instance='owned')
        response=Mock();response.read.return_value=json.dumps({'gameId':'pico','instance':'foreign'}).encode()
        response.__enter__=Mock(return_value=response);response.__exit__=Mock(return_value=False)
        with patch('urllib.request.urlopen',return_value=response):
            self.assertIsNone(self.runtime.health('pico'))
            response.read.return_value=json.dumps({'gameId':'pico','instance':'owned'}).encode()
            self.assertEqual(self.runtime.health('pico')['instance'],'owned')

    def test_concurrent_start_creates_exactly_one_owned_process(self):
        process=Mock(pid=42,poll=Mock(return_value=None))
        with patch.object(self.runtime,'occupied',return_value=False),patch.object(self.runtime,'health',return_value={'running':True}),patch('서버.game_runtime.subprocess.Popen',return_value=process) as launch,patch('서버.game_runtime.process_metrics',return_value={}):
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(lambda _:self.runtime.start('pico'),range(8)))
            launch.assert_called_once()
            self.assertEqual(launch.call_args.kwargs['env']['PICO_PORT'],'5000')

    def test_unhealthy_start_does_not_claim_success_or_spawn_duplicate(self):
        self.runtime.states['pico'].update(proc=Mock(pid=42,poll=Mock(return_value=None)),started=0)
        with patch.object(self.runtime,'health',return_value=None),patch('서버.game_runtime.subprocess.Popen') as launch:
            with self.assertRaises(RuntimeErrorResponse):self.runtime.start('pico')
            launch.assert_not_called()

    def test_edu_runner_without_libraries_is_not_ready_and_refuses_to_start(self):
        # Edu Runner 3D's libraries are installed on the first START.bat run, not shipped in the ZIP.
        with tempfile.TemporaryDirectory() as folder:
            modules = Path(folder) / "node_modules"
            for name in ("express", "qrcode", "socket.io", "socket.io-client", "three"):
                (modules / name).mkdir(parents=True)
                (modules / name / "package.json").write_text("{}", encoding="utf-8")
            with patch.object(self.runtime, "_get_descriptor", return_value=Mock(module_dir=Path(folder))):
                self.assertEqual(self.runtime.missing_libraries("edu-runner-3d"), ["@prisma/client"])
                (modules / "@prisma" / "client").mkdir(parents=True)
                (modules / "@prisma" / "client" / "package.json").write_text("{}", encoding="utf-8")
                self.assertEqual(self.runtime.missing_libraries("edu-runner-3d"), [])
        self.assertEqual(self.runtime.missing_libraries("pico"), [])
        scope = {"teacher_id": "t", "class_id": "synthetic-class"}
        with patch.object(self.runtime, "missing_libraries", return_value=["three"]), \
                patch.object(self.runtime, "occupied", return_value=False), \
                patch.object(self.runtime, "health", return_value=None), \
                patch("서버.game_runtime.subprocess.Popen") as popen:
            status = self.runtime.status("edu-runner-3d")
            self.assertEqual((status["running"], status["phase"], status["missingLibraries"]), (False, "not_ready", ["three"]))
            with self.assertRaises(RuntimeErrorResponse) as caught:
                self.runtime.start("edu-runner-3d", scope)
            popen.assert_not_called()
        self.assertEqual(caught.exception.status, 503)
        self.assertIn("START.bat", str(caught.exception))
        self.assertIsNone(self.runtime.states["edu-runner-3d"]["scope"])
        self.assertEqual(self.runtime.states["edu-runner-3d"]["events"][-1]["outcome"], "not_ready")

    def test_launcher_keeps_going_without_edu_runner_libraries(self):
        source = (ROOT / "launch.py").read_text(encoding="utf-8")
        block = source[source.index("runner_dir = ROOT"):source.index("[확인] 실행 환경 검사 완료.")]
        self.assertNotRegex(block, r"\breturn\b")
        self.assertIn("에듀런 3D만 쓸 수 없고 나머지는 그대로 실행합니다", block)
        from 서버.game_runtime import RUNTIME_LIBRARIES
        for name in RUNTIME_LIBRARIES["edu-runner-3d"]:
            self.assertIn("require('" + name + "')", block)

    def test_cleanup_reaps_then_kills_only_owned_child_on_timeout(self):
        process=Mock(poll=Mock(return_value=None),wait=Mock(side_effect=[subprocess.TimeoutExpired('node',3),0]))
        self.runtime.states['pico']['proc']=process
        self.runtime.close()
        process.terminate.assert_called_once();process.kill.assert_called_once()
        self.assertTrue(self.runtime.closed)
        with self.assertRaises(RuntimeErrorResponse):self.runtime.start('donut')

    def test_running_scope_cannot_change_and_release_requires_stopped(self):
        scope={'teacher_id':'t','class_id':'c'}
        self.runtime.states['pico'].update(proc=Mock(poll=Mock(return_value=None)),scope=scope)
        with self.assertRaises(RuntimeErrorResponse):self.runtime.start('pico',None)
        with self.assertRaises(RuntimeErrorResponse):self.runtime.release('pico')

    def test_ticket_binds_request_scope_instance_and_expiry(self):
        token=proxy_ticket('secret','pico','instance',{'teacher_id':'t','class_id':'c'},'student','GET','/ws')
        value,signature=token.split('.')
        self.assertEqual(signature,hmac.new(b'secret',value.encode(),hashlib.sha256).hexdigest())
        import base64
        payload=json.loads(base64.urlsafe_b64decode(value+'='*(-len(value)%4)))
        self.assertEqual((payload['game'],payload['method'],payload['path']),('pico','GET','/ws'))
        self.assertNotIn('api_key',payload)

    def test_gateway_only_accepts_fixed_registry_nontraversing_paths(self):
        self.assertEqual(resolve_route('/play/pico/dashboard?x=1'),('pico','/dashboard?x=1'))
        self.assertIsNone(resolve_route('/play/not-a-game/'))
        for path in ['/play/pico/../server.js','/play/pico/%2e%2e/server.js','/play/pico/a%5cb']:
            with self.assertRaises(RuntimeErrorResponse):resolve_route(path)

class GameAccountTests(unittest.TestCase):
    def setUp(self):
        (ROOT/'tests/tmp').mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'tests/tmp')
        self.db=Path(self.temp.name)/'synthetic.sqlite3'
        self.service=EssayService(self.db)
        for id,role in [('t','teacher'),('other','teacher'),('s','student'),('outside','student')]:
            self.service.create_user(id,role,id)
            self.service.credential_setup(id,id,'synthetic-password') if hasattr(self.service,'credential_setup') else None
        self.class_id=self.service.new_class('t',{'name':'합성 학급'})['id']
        with self.service.connection() as db:
            db.execute("INSERT INTO class_members(class_id,student_id,joined_at) VALUES(?,?,?)",(self.class_id,'s','synthetic'))
        self.scope={'teacher_id':'t','class_id':self.class_id}
        self.runtime=GameRuntime(ROOT,'secret',lambda:{},lambda:'http',lambda:None,GameScopeStore(self.db))
        self.runtime.states['pico']['scope']=self.scope
        self.patch=patch.object(essay_api,'store',return_value=self.service);self.patch.start()

    def tearDown(self):
        self.patch.stop();self.temp.cleanup()

    def handler(self,user=None,legacy=None,path='/play/pico/student.html',method='GET'):
        handler=Handler(path,{},legacy,method,'192.168.0.2',None,None)
        handler.headers['Cookie']='essay_session=synthetic' + ('; '+handler.headers.get('Cookie','') if legacy else '')
        return handler

    def test_owner_only_control_even_with_other_legacy_teacher_cookie(self):
        for user in [None,{'id':'other','role':'teacher'},{'id':'s','role':'student'}]:
            with patch.object(game_access,'actor',return_value=user):
                with self.assertRaises(RuntimeErrorResponse):game_access.authorize(self.handler(legacy='teacher'),self.runtime,'pico',True)
        with patch.object(game_access,'actor',return_value={'id':'t','role':'teacher'}):
            self.assertEqual(game_access.authorize(self.handler(),self.runtime,'pico',True),'teacher')

    def test_member_only_participation_and_membership_revocation(self):
        with patch.object(game_access,'actor',return_value={'id':'s','role':'student'}):
            self.assertEqual(game_access.authorize(self.handler(),self.runtime,'pico'),'student')
            with self.service.connection() as db:
                db.execute("UPDATE class_members SET status='inactive' WHERE student_id='s'")
            with self.assertRaises(RuntimeErrorResponse):game_access.authorize(self.handler(),self.runtime,'pico')
        with patch.object(game_access,'actor',return_value={'id':'outside','role':'student'}):
            with self.assertRaises(RuntimeErrorResponse):game_access.authorize(self.handler(),self.runtime,'pico')

    def test_class_selection_is_owner_checked_not_payload_trusted(self):
        with patch.object(game_access,'actor',return_value={'id':'other','role':'teacher'}):
            with self.assertRaises(RuntimeErrorResponse):game_access.class_scope(self.handler(),self.class_id)
        with patch.object(game_access,'actor',return_value={'id':'t','role':'teacher'}):
            self.assertEqual(game_access.class_scope(self.handler(),self.class_id),self.scope)

    def test_reservation_persists_without_modifying_essay_rows_and_releases(self):
        with self.service.read_connection() as db:
            before=[tuple(r) for r in db.execute('SELECT * FROM users ORDER BY id')]
        store=GameScopeStore(self.db);store.save('pico',self.scope)
        restored=GameRuntime(ROOT,'new-secret',lambda:{},lambda:'http',lambda:None,store)
        self.assertEqual(restored.states['pico']['scope'],self.scope)
        restored.release('pico');self.assertEqual(store.load(),{})
        with self.service.read_connection() as db:
            self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM users ORDER BY id')],before)

    def test_corrupt_reservation_never_downgrades_to_shared_mode(self):
        store=GameScopeStore(self.db);store.save('pico',self.scope)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE game_runtime_scopes SET scope_json='{}'")
        with self.assertRaises(RuntimeErrorResponse):store.load()

    def test_archived_class_denies_play_but_owner_can_stop_release(self):
        with self.service.connection() as db:
            db.execute("UPDATE classes SET status='archived' WHERE id=?",(self.class_id,))
        with patch.object(game_access,'actor',return_value={'id':'t','role':'teacher'}):
            with self.assertRaises(RuntimeErrorResponse):game_access.authorize(self.handler(),self.runtime,'pico')
            self.assertEqual(game_access.authorize(self.handler(),self.runtime,'pico',True),'teacher')

    def test_explicit_shared_game_grant_keeps_owner_scope_and_revokes(self):
        with self.service.connection() as db:self.service.credential(db,'other','shared-game','synthetic-password')
        grant={'class_id':self.class_id,'login':'shared-game','actions':['read','game'],'subjects':[],'revision':0}
        self.service.grant_save('t',grant)
        with patch.object(game_access,'actor',return_value={'id':'other','role':'teacher'}):
            self.assertEqual(game_access.class_scope(self.handler(),self.class_id),self.scope)
            self.assertEqual(game_access.authorize(self.handler(),self.runtime,'pico',True),'teacher')
            self.service.grant_save('t',{**grant,'revision':1,'revoked':True})
            with self.assertRaises(RuntimeErrorResponse):game_access.authorize(self.handler(),self.runtime,'pico',True)


class StaticEntryHealthTests(unittest.TestCase):
    """Synthetic temp modules: a static game is healthy only while its entry file exists."""
    MANIFEST = {
        "schema_version": "1.0", "name": "합성 정적 게임", "version": "1.0.0", "author": "합성",
        "description": "합성", "category": "기타",
        "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
        "endpoints": {"teacher": None, "student": "/index.html"}, "transports": ["http"],
        "permissions": {"scope_required": False, "allowed_roles": ["teacher", "student"]},
        "storage": {"persists_data": False, "backup_supported": False},
    }

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        installed = self.root / "installed_modules"
        for key in ("synthetic-present", "synthetic-missing"):
            module = installed / key
            module.mkdir(parents=True)
            (module / "manifest.json").write_text(json.dumps({**self.MANIFEST, "id": key}), encoding="utf-8")
            (module / "index.html").write_text("<h1>합성</h1>", encoding="utf-8")
        # Built-in static modules resolve under <root>/게임_서버/games, absent in this temp root.
        self.registry = GameRegistry(self.root, installed_modules_dir=installed, load_builtins=True)
        self.store = Mock()
        self.store.load.return_value = {}
        self.runtime = GameRuntime(self.root, "synthetic-secret", lambda: {}, lambda: "http",
                                   lambda: None, self.store, registry=self.registry)
        (installed / "synthetic-missing" / "index.html").unlink()

    def tearDown(self):
        self.temp.cleanup()

    def test_present_entry_stays_healthy(self):
        self.assertEqual(self.runtime.health("synthetic-present"), {"gameId": "synthetic-present", "status": "healthy"})
        status = self.runtime.status("synthetic-present")
        self.assertEqual((status["running"], status["phase"]), (True, "healthy"))

    def test_missing_entry_is_not_reported_running(self):
        for key in ("synthetic-missing", "fraction_blitz", "word_match"):
            with self.subTest(key=key):
                self.assertIsNone(self.runtime.health(key))
                status = self.runtime.status(key)
                self.assertEqual((status["running"], status["phase"]), (False, "missing_entry"))

    def test_start_with_missing_entry_refuses_before_saving_scope(self):
        scope = {"teacher_id": "t", "class_id": "synthetic-class"}
        with self.assertRaises(RuntimeErrorResponse) as caught:
            self.runtime.start("synthetic-missing", scope)
        self.assertEqual(caught.exception.status, 503)
        self.assertIsNone(self.runtime.states["synthetic-missing"]["scope"])
        self.store.save.assert_not_called()
        self.assertEqual(self.runtime.states["synthetic-missing"]["events"][-1]["outcome"], "missing_entry")
        started = self.runtime.start("synthetic-present", scope)
        self.assertEqual((started["running"], started["scope"]), (True, scope))
        self.store.save.assert_called_once_with("synthetic-present", scope)

    def test_participation_lists_only_games_with_entry(self):
        handler = Mock(path="/api/games/participation", command="GET")
        handler.same_origin.return_value = True
        with patch.object(game_access, "actor", return_value={"id": "s", "role": "student"}), \
                patch.object(game_access, "authorize", return_value="student"):
            self.assertTrue(game_api.dispatch(handler, self.runtime, lambda *_: None, "127.0.0.1", 8000))
        status, body = handler.json_response.call_args.args
        self.assertEqual(status, 200)
        self.assertEqual([game["id"] for game in body["games"]], ["synthetic-present"])
