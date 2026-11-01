"""Game boundary regressions with temporary modules; no child processes."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_classroom_server import Handler
from test_game_installer_phase4 import GameInstallerPhase4Tests as _InstallerFixture
from test_firebase_learning_extensions import MockFirestore, MockIdentityService
from 서버 import game_gateway, game_api, game_installer
from 서버.game_registry import GameRegistry
from 서버.game_runtime import RuntimeErrorResponse
from cloud.engine_bridge import EngineBridge
from cloud.identity import IdentityError
from cloud.tasks_announcements import TasksAnnouncementsService

ROOT = Path(__file__).resolve().parents[1]


class ReviewGameBoundaries(unittest.TestCase):
    def test_task_initialization_preserves_a_concurrent_completion(self):
        db = MockFirestore()
        service = TasksAnnouncementsService(MockIdentityService(db), None)
        record = db.collection('generalTaskRecords').document('task-one__student-one')
        db.before_commit = lambda: record.set({'id': record.id, 'status': 'completed', 'revision': 2})
        service._ensure_task_records('task-one', 'class-one', 'selected', ['student-one'])
        self.assertEqual(record.get().to_dict()['status'], 'completed')
        self.assertEqual(record.get().to_dict()['revision'], 2)

    def test_opaque_module_assets_require_a_live_module_bound_capability(self):
        key = 'drawer-sort'
        registry = GameRegistry(ROOT, load_builtins=True)
        runtime = SimpleNamespace(registry=registry, states={key: {'scope': {'class_id': 'c', 'teacher_id': 't'}}},
                                  public_origin=lambda: 'http://localhost:8000')
        first = Handler('/play/drawer-sort/index.html', None, 'teacher', 'GET', '127.0.0.1', None, None)
        self.assertTrue(game_gateway.relay(first, runtime, lambda _: 'teacher'))
        self.assertEqual(first.status, 200)
        html = first.wfile.getvalue().decode()
        asset_path = re.search(r'src="(/play/drawer-sort/__assets/[^\"]+\.js)"', html)[1]
        self.assertNotIn('classroom_teacher=', html)
        asset = Handler(asset_path, None, None, 'GET', '127.0.0.1', 'null', None)
        def authorize(_):
            self.assertEqual(asset.headers['Cookie'], first.headers['Cookie'])
            return 'teacher'
        game_gateway.relay(asset, runtime, authorize)
        self.assertEqual(asset.status, 200)
        self.assertEqual(asset.response_headers['Access-Control-Allow-Origin'], 'null')
        revoked = Handler(asset_path, None, None, 'GET', '127.0.0.1', 'null', None)
        def reject(_): raise RuntimeErrorResponse('revoked', 403)
        game_gateway.relay(revoked, runtime, reject)
        self.assertEqual(revoked.status, 403)
        runtime.states[key]['scope']['class_id'] = 'other'
        changed = Handler(asset_path, None, None, 'GET', '127.0.0.1', 'null', None)
        game_gateway.relay(changed, runtime, lambda _: 'teacher')
        self.assertEqual(changed.status, 403)

    def test_lease_renewal_is_fenced_and_room_bound_without_an_individual_session(self):
        db = MockFirestore()
        identity = MockIdentityService(db)
        bridge = EngineBridge(identity, None)
        lease = db.collection('engineLeases').document('pico__class-one')
        room = db.collection('gameRooms').document('pico__class-one')
        lease.set({'runtime_id': 'runtime-one', 'class_id': 'class-one', 'fence': 4,
                   'expires_at': datetime.now(timezone.utc) + timedelta(seconds=30)})
        room.set({'status': 'running', 'run_id': 'run-one'})
        payload = {'game_id': 'pico', 'class_id': 'class-one', 'runtime_id': 'runtime-one', 'fence': 4, 'run_id': 'run-one'}
        with patch.object(bridge, 'authorize', side_effect=AssertionError('individual session used')):
            self.assertEqual(bridge.renew_lease(payload), {'fence': 4})
        for delta in ({'fence': 3}, {'runtime_id': 'other-runtime'}, {'run_id': 'old-run'}):
            with self.assertRaises(IdentityError): bridge.renew_lease(dict(payload, **delta))
        room.update({'status': 'stopped'})
        with self.assertRaises(IdentityError): bridge.renew_lease(payload)


class ReviewInstallerBoundaries(unittest.TestCase):
    setUp = _InstallerFixture.setUp
    tearDown = _InstallerFixture.tearDown

    def test_foreign_teacher_cannot_uninstall_reserved_module(self):
        game_installer.install_from_catalog('quiz-cards', project_root=self.tmp_dir,
            installed_dir=self.installed_dir, runtime=self.runtime)
        self.runtime.states['quiz-cards']['scope'] = {'teacher_id': 'owner', 'class_id': 'class-one'}
        handler = Handler('/api/games/quiz-cards/uninstall', {'keep_data': False}, 'teacher',
                          'POST', '127.0.0.1', None, None)
        with patch('서버.game_access.actor', return_value={'id': 'other', 'role': 'teacher'}):
            game_api.dispatch(handler, self.runtime, lambda _: None, '127.0.0.1', 8000)
        self.assertEqual(handler.status, 403)
        self.assertTrue((self.installed_dir / 'quiz-cards').exists())
        self.assertEqual(self.runtime.states['quiz-cards']['scope']['teacher_id'], 'owner')

    def test_catalog_inspection_does_not_depend_on_install_branch_import(self):
        handler = Handler('/api/games/inspect', {'catalog_id': 'quiz-cards'}, 'teacher',
                          'POST', '127.0.0.1', None, None)
        handler.headers['Content-Type'] = 'application/json'
        game_api.dispatch(handler, self.runtime, lambda _: None, '127.0.0.1', 8000)
        self.assertEqual(handler.status, 200)
        self.assertTrue(json.loads(handler.wfile.getvalue())['valid'])


del _InstallerFixture
