"""Synthetic tests for the classroom toolkit (공통 수업 도구).

Covers the local SQLite mixin (서버.essay_toolkit) and the cloud Firestore
service (cloud.classroom_toolkit) with the same behavioural contract:

- Two teachers / two classes strict state isolation.
- Student control denial and view-subset delivery (timer + focus only).
- Timer lifecycle (start/pause/resume/stop/reset) and revision conflict (409).
- Timer revision race resolved by atomic optimistic concurrency.
- Focus guide manual clear + expiry reported inactive without any write.
- Drawing board persistence, explicit clear, and stroke sanitization.
- Student picker exclude/include/reset/record with cross-class rejection.
- Read path never writes: repeated reads leave revision / audit logs untouched
  (so a per-second display refresh cannot be the source of Firestore writes).
- Zero side-effects on essay answers while the timer runs.
- Additive SQLite migration from a synthetic pre-toolkit (old-version) DB.
- Cloud HTTP route dispatch and Origin security.
"""
import copy
import tempfile
import threading
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path

from 서버.essay_service import EssayService, EssayError
from cloud.identity import IdentityError
from cloud.classroom_toolkit import ClassroomToolkitService
from cloud.classroom_toolkit_routes import dispatch_classroom_toolkit_route

ROOT = Path(__file__).resolve().parents[1]


# ==============================================================================
# In-Memory Firestore Mock (mirrors tests/test_tasks_announcements.py)
# ==============================================================================

class MockSnapshot:
    def __init__(self, doc_id, data, exists=True, col_ref=None):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = exists
        self.reference = MockDocumentReference(col_ref, doc_id) if col_ref else None

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data is not None else None


class MockDocumentReference:
    def __init__(self, col_ref, doc_id):
        self.col_ref = col_ref
        self.id = doc_id

    def get(self, transaction=None):
        return self.col_ref._get_snapshot(self.id)

    def set(self, data):
        self.col_ref._set_data(self.id, data)

    def update(self, data):
        self.col_ref._update_data(self.id, data)

    def delete(self):
        self.col_ref._delete_data(self.id)


class MockQuery:
    def __init__(self, col_ref, filters=None):
        self.col_ref = col_ref
        self.filters = filters or []

    def where(self, field, op, value):
        new_filters = list(self.filters)
        new_filters.append((field, op, value))
        return MockQuery(self.col_ref, new_filters)

    def stream(self, transaction=None):
        for doc_id, data in list(self.col_ref._docs.items()):
            match = True
            for field, op, val in self.filters:
                doc_val = data.get(field)
                if op == "==":
                    if doc_val != val:
                        match = False
                        break
                elif op == "in":
                    if doc_val not in val:
                        match = False
                        break
            if match:
                yield MockSnapshot(doc_id, data, exists=True, col_ref=self.col_ref)


class MockCollectionReference:
    def __init__(self, db, name):
        self.db = db
        self.name = name
        self._docs = {}

    def document(self, doc_id=None):
        if not doc_id:
            doc_id = uuid.uuid4().hex
        return MockDocumentReference(self, str(doc_id))

    def _get_snapshot(self, doc_id):
        if doc_id in self._docs:
            return MockSnapshot(doc_id, self._docs[doc_id], exists=True, col_ref=self)
        return MockSnapshot(doc_id, None, exists=False, col_ref=self)

    def _set_data(self, doc_id, data):
        self._docs[doc_id] = copy.deepcopy(data)
        self.db.revision += 1

    def _update_data(self, doc_id, data):
        if doc_id not in self._docs:
            self._docs[doc_id] = {}
        self._docs[doc_id].update(copy.deepcopy(data))
        self.db.revision += 1

    def _delete_data(self, doc_id):
        self._docs.pop(doc_id, None)
        self.db.revision += 1

    def where(self, field, op, value):
        return MockQuery(self, [(field, op, value)])

    def stream(self):
        for doc_id, data in list(self._docs.items()):
            yield MockSnapshot(doc_id, data, exists=True, col_ref=self)


class MockBatch:
    def __init__(self, db):
        self.db = db
        self._actions = []

    def set(self, ref, data, merge=False):
        self._actions.append(("update" if merge else "set", ref, data))

    def update(self, ref, data):
        self._actions.append(("update", ref, data))

    def create(self, ref, data):
        self._actions.append(("create", ref, data))

    def delete(self, ref):
        self._actions.append(("delete", ref, None))

    def commit(self):
        saved = {name: copy.deepcopy(col._docs) for name, col in self.db._cols.items()}
        try:
            for index, (act, ref, data) in enumerate(self._actions):
                if self.db.fail_commit_after == index:
                    self.db.fail_commit_after = None
                    raise RuntimeError("synthetic commit failure")
                if act == "create":
                    if ref.get().exists:
                        raise AssertionError("create must not overwrite existing documents")
                    ref.set(data)
                elif act == "set":
                    ref.set(data)
                elif act == "update":
                    ref.update(data)
                elif act == "delete":
                    ref.delete()
        except Exception:
            for name, col in self.db._cols.items():
                col._docs = saved.get(name, {})
            raise
        finally:
            self._actions.clear()


class MockTransaction(MockBatch):
    def record_read(self):
        if self._actions:
            raise AssertionError("Firestore transactions require all reads before writes")

    def get(self, ref):
        return ref.get(transaction=self)


class MockFirestore:
    def __init__(self):
        self._cols = {}
        self.revision = 0
        self.fail_commit_after = None
        self.before_commit = None
        self.lock = threading.RLock()

    def collection(self, name):
        if name not in self._cols:
            self._cols[name] = MockCollectionReference(self, name)
        return self._cols[name]

    def batch(self):
        return MockBatch(self)

    def transaction(self, max_attempts=5):
        return MockTransaction(self)


class MockIdentityService:
    def __init__(self, db):
        self.db = db
        self._sessions = {}

    @property
    def _transactional(self):
        def dec(fn):
            def wrapper(*args, **kwargs):
                transaction = args[0]
                with self.db.lock:
                    for _ in range(5):
                        transaction._actions.clear()
                        revision = self.db.revision
                        result = fn(*args, **kwargs)
                        if self.db.before_commit:
                            hook, self.db.before_commit = self.db.before_commit, None
                            hook()
                        if revision != self.db.revision:
                            continue
                        transaction.commit()
                        return result
                    raise IdentityError("도구 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409, "CONCURRENCY_CONFLICT")
            return wrapper
        return dec

    def session(self, cookie):
        if cookie in self._sessions:
            return self._sessions[cookie]
        raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        teacher_doc = self.db.collection("teachers").document(uid).get()
        if not teacher_doc.exists:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        teacher = teacher_doc.to_dict() or {}
        if teacher.get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")

        room_doc = self.db.collection("classes").document(class_id).get()
        if not room_doc.exists:
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        room = room_doc.to_dict() or {}
        if room.get("active") is not True:
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")

        if room.get("owner_id") == teacher.get("id", uid):
            return room
        raise IdentityError("학급 또는 작업 권한을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")

    def authorize_student_class(self, student_id, class_id):
        student_doc = self.db.collection("students").document(student_id).get()
        if not student_doc.exists or (student_doc.to_dict() or {}).get("active") is not True:
            raise IdentityError("학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")

        member_doc = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        if not member_doc.exists or (member_doc.to_dict() or {}).get("active") is not True:
            raise IdentityError("현재 학급의 학생 계정이 아닙니다.", 403, "CLASS_ACCESS_DENIED")

        room_doc = self.db.collection("classes").document(class_id).get()
        if not room_doc.exists or (room_doc.to_dict() or {}).get("active") is not True:
            raise IdentityError("현재 학급의 학생 계정이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        return student_doc.to_dict()


# ==============================================================================
# Local SQLite Tests
# ==============================================================================

class LocalClassroomToolkitTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "tests" / "tmp").mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "tests" / "tmp")
        self.db_path = Path(self.temp.name) / "test_toolkit.sqlite3"
        self.store = EssayService(self.db_path)

        self.store.create_user("teacher_1", "teacher", "교사 1")
        self.store.create_user("teacher_2", "teacher", "교사 2")

        self.class_1 = self.store.new_class("teacher_1", {"name": "5학년 1반", "grade": "5", "section": "1"})["id"]
        self.class_2 = self.store.new_class("teacher_2", {"name": "5학년 2반", "grade": "5", "section": "2"})["id"]

        self.s1_1 = self.store.student("teacher_1", {"class_id": self.class_1, "name": "김하나", "number": "1"})["id"]
        self.s1_2 = self.store.student("teacher_1", {"class_id": self.class_1, "name": "이둘", "number": "2"})["id"]
        self.s2_1 = self.store.student("teacher_2", {"class_id": self.class_2, "name": "박셋", "number": "1"})["id"]

    def tearDown(self):
        self.temp.cleanup()

    def _audit_count(self):
        with self.store.connection() as db:
            return db.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]

    def test_01_local_two_teacher_two_class_isolation(self):
        # Teacher 1 configures tools in Class 1
        self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "start", "duration_seconds": 300})
        self.store.toolkit_focus("teacher_1", {"class_id": self.class_1, "action": "publish", "message": "1반 집중"})
        self.store.toolkit_board("teacher_1", {"class_id": self.class_1, "action": "save",
                                               "strokes": [{"points": [[0.1, 0.1], [0.2, 0.2]], "mode": "pen"}]})

        # Teacher 2's class is untouched
        view2 = self.store.get_toolkit_state("teacher_2", self.class_2)
        self.assertEqual(view2["class_id"], self.class_2)
        self.assertEqual(view2["timer"]["state"], "idle")
        self.assertFalse(view2["focus"]["active"])
        self.assertEqual(view2["board"]["strokes"], [])
        self.assertEqual(view2["picker"]["excluded_ids"], [])

        # Teacher 2 cannot read or control Teacher 1's class
        for call in (
            lambda: self.store.get_toolkit_state("teacher_2", self.class_1),
            lambda: self.store.toolkit_timer("teacher_2", {"class_id": self.class_1, "action": "start", "duration_seconds": 60}),
            lambda: self.store.toolkit_focus("teacher_2", {"class_id": self.class_1, "action": "publish", "message": "x"}),
            lambda: self.store.toolkit_board("teacher_2", {"class_id": self.class_1, "action": "clear"}),
            lambda: self.store.toolkit_picker("teacher_2", {"class_id": self.class_1, "action": "reset"}),
        ):
            with self.assertRaises(EssayError) as ctx:
                call()
            self.assertEqual(ctx.exception.status, 403)

        # Teacher 1's class state is intact after the denied attempts
        view1 = self.store.get_toolkit_state("teacher_1", self.class_1)
        self.assertEqual(view1["timer"]["state"], "running")
        self.assertTrue(view1["focus"]["active"])
        self.assertEqual(len(view1["board"]["strokes"]), 1)

    def test_02_local_timer_lifecycle_and_revision_conflict(self):
        # Fresh state: revision 1, idle
        view = self.store.get_toolkit_state("teacher_1", self.class_1)
        self.assertEqual(view["timer"]["revision"], 1)
        self.assertEqual(view["timer"]["state"], "idle")

        started = self.store.toolkit_timer("teacher_1", {
            "class_id": self.class_1, "action": "start", "duration_seconds": 300,
            "expected_revision": 1,
        })
        self.assertEqual(started["state"], "running")
        self.assertEqual(started["revision"], 2)
        self.assertTrue(started["active"])
        self.assertGreater(started["seconds_left"], 290)

        # Stale expected_revision is rejected with 409
        with self.assertRaises(EssayError) as ctx:
            self.store.toolkit_timer("teacher_1", {
                "class_id": self.class_1, "action": "pause", "expected_revision": 1,
            })
        self.assertEqual(ctx.exception.status, 409)

        paused = self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "pause", "expected_revision": 2})
        self.assertEqual(paused["state"], "paused")
        self.assertGreater(paused["remaining_seconds"], 290)

        # Cannot pause twice
        with self.assertRaises(EssayError) as ctx:
            self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "pause", "expected_revision": 3})
        self.assertEqual(ctx.exception.status, 400)

        resumed = self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "resume", "expected_revision": 3})
        self.assertEqual(resumed["state"], "running")
        self.assertTrue(resumed["active"])

        stopped = self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "stop", "expected_revision": 4})
        self.assertEqual(stopped["state"], "idle")
        self.assertEqual(stopped["remaining_seconds"], 0)

        # resume without a paused timer is rejected
        with self.assertRaises(EssayError) as ctx:
            self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "resume", "expected_revision": 5})
        self.assertEqual(ctx.exception.status, 400)

        self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "start", "duration_seconds": 120, "expected_revision": 5})
        reset = self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "reset", "expected_revision": 6})
        self.assertEqual(reset["state"], "idle")
        self.assertEqual(reset["duration_seconds"], 0)

        # Invalid durations
        for bad in (0, -5, 25 * 60 * 60, "soon"):
            with self.assertRaises(EssayError) as ctx:
                self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "start", "duration_seconds": bad})
            self.assertEqual(ctx.exception.status, 400)

    def test_03_local_student_view_subset_and_control_denied(self):
        self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "start", "duration_seconds": 300})
        self.store.toolkit_focus("teacher_1", {"class_id": self.class_1, "action": "publish",
                                               "message": "조용히 읽어 봅시다.", "page_scope": "inquiry"})
        # Board + picker must never leak to a student view.
        self.store.toolkit_board("teacher_1", {"class_id": self.class_1, "action": "save",
                                               "strokes": [{"points": [[0.3, 0.3], [0.4, 0.4]], "mode": "pen"}]})
        self.store.toolkit_picker("teacher_1", {"class_id": self.class_1, "action": "exclude", "student_id": self.s1_2})

        views = self.store.get_toolkit_state(self.s1_1)
        self.assertIsInstance(views, list)
        self.assertEqual([v["class_id"] for v in views], [self.class_1])
        view = views[0]
        self.assertEqual(view["class_name"], "5학년 1반")
        self.assertIn("server_now", view)
        self.assertIn("timer", view)
        self.assertIn("focus", view)
        self.assertNotIn("board", view)
        self.assertNotIn("picker", view)
        self.assertEqual(view["timer"]["state"], "running")
        self.assertTrue(view["focus"]["active"])
        self.assertEqual(view["focus"]["message"], "조용히 읽어 봅시다.")

        # A student cannot control any tool.
        for call in (
            lambda: self.store.toolkit_timer(self.s1_1, {"class_id": self.class_1, "action": "start", "duration_seconds": 60}),
            lambda: self.store.toolkit_focus(self.s1_1, {"class_id": self.class_1, "action": "publish", "message": "x"}),
            lambda: self.store.toolkit_board(self.s1_1, {"class_id": self.class_1, "action": "clear"}),
            lambda: self.store.toolkit_picker(self.s1_1, {"class_id": self.class_1, "action": "reset"}),
        ):
            with self.assertRaises(EssayError) as ctx:
                call()
            self.assertEqual(ctx.exception.status, 403)

        # A student of another class cannot read this class's toolkit.
        with self.assertRaises(EssayError) as ctx:
            self.store.get_toolkit_state(self.s2_1, self.class_1)
        self.assertEqual(ctx.exception.status, 403)

        # Student 2's own view is unaffected by Class 1 state.
        other = self.store.get_toolkit_state(self.s2_1)
        self.assertEqual([v["class_id"] for v in other], [self.class_2])
        self.assertFalse(other[0]["focus"]["active"])
        self.assertEqual(other[0]["timer"]["state"], "idle")

    def test_04_local_focus_expiry_reported_inactive_without_write(self):
        self.store.toolkit_focus("teacher_1", {
            "class_id": self.class_1, "action": "publish", "message": "만료 테스트", "duration_seconds": 60,
        })
        before = self.store.get_toolkit_state("teacher_1", self.class_1)
        self.assertTrue(before["focus"]["active"])
        revision = before["focus"]["revision"]

        # Age the focus guide directly (no service write) to simulate expiry.
        with self.store.connection() as db:
            db.execute("UPDATE class_focus_guides SET ends_at='2000-01-01T00:00:00+00:00' WHERE class_id=?",
                       (self.class_1,))
        audits_before = self._audit_count()

        after = self.store.get_toolkit_state("teacher_1", self.class_1)
        self.assertFalse(after["focus"]["active"])
        self.assertEqual(after["focus"]["seconds_left"], 0)
        self.assertEqual(after["focus"]["revision"], revision)
        # Reads never write.
        self.assertEqual(self._audit_count(), audits_before)

        # Manual clear also returns inactive.
        cleared = self.store.toolkit_focus("teacher_1", {"class_id": self.class_1, "action": "clear"})
        self.assertFalse(cleared["active"])

    def test_05_local_board_persist_clear_and_sanitize(self):
        strokes = [
            {"points": [[0.1, 0.1], [0.2, 0.2]], "mode": "pen", "color": "#dc2626", "width": 4},
            {"points": [[0.5, 0.5]], "mode": "eraser", "color": "#000000", "width": "bad"},
        ]
        saved = self.store.toolkit_board("teacher_1", {"class_id": self.class_1, "action": "save", "strokes": strokes})
        self.assertEqual(saved["revision"], 2)
        self.assertEqual(saved["strokes"][0]["color"], "#dc2626")
        self.assertEqual(saved["strokes"][0]["width"], 4)
        # Unknown colour resets to default, bad width resets to 3, eraser kept.
        self.assertEqual(saved["strokes"][1]["mode"], "eraser")
        self.assertEqual(saved["strokes"][1]["color"], "#1f2937")
        self.assertEqual(saved["strokes"][1]["width"], 3)

        # Persisted on a fresh read (reopens with the same board).
        reopened = self.store.get_toolkit_state("teacher_1", self.class_1)
        self.assertEqual(len(reopened["board"]["strokes"]), 2)

        # Non-numeric / malformed points are dropped, not stored.
        mixed = self.store.toolkit_board("teacher_1", {
            "class_id": self.class_1, "action": "save",
            "strokes": [{"points": [[0.1, 0.1], [1, 2, 3], "bad", [True, False], [0.7, 0.8]], "mode": "pen"}],
        })
        self.assertEqual(mixed["strokes"][0]["points"], [[0.1, 0.1], [0.7, 0.8]])

        # Malformed payload rejected.
        with self.assertRaises(EssayError) as ctx:
            self.store.toolkit_board("teacher_1", {"class_id": self.class_1, "action": "save", "strokes": "nope"})
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(EssayError) as ctx:
            self.store.toolkit_board("teacher_1", {"class_id": self.class_1, "action": "save", "strokes": [{"points": "bad"}]})
        self.assertEqual(ctx.exception.status, 400)

        cleared = self.store.toolkit_board("teacher_1", {"class_id": self.class_1, "action": "clear"})
        self.assertEqual(cleared["strokes"], [])
        self.assertEqual(self.store.get_toolkit_state("teacher_1", self.class_1)["board"]["strokes"], [])

    def test_06_local_picker_flow(self):
        self.store.toolkit_picker("teacher_1", {"class_id": self.class_1, "action": "exclude", "student_id": self.s1_1})
        view = self.store.get_toolkit_state("teacher_1", self.class_1)
        self.assertEqual(view["picker"]["excluded_ids"], [self.s1_1])
        roster = {m["id"]: m for m in view["picker"]["roster"]}
        self.assertTrue(roster[self.s1_1]["excluded"])
        self.assertFalse(roster[self.s1_2]["excluded"])
        self.assertEqual(roster[self.s1_1]["number"], "1")

        picked = self.store.toolkit_picker("teacher_1", {"class_id": self.class_1, "action": "record", "student_id": self.s1_2})
        self.assertEqual(picked["last_picked_id"], self.s1_2)

        self.store.toolkit_picker("teacher_1", {"class_id": self.class_1, "action": "include", "student_id": self.s1_1})
        view = self.store.get_toolkit_state("teacher_1", self.class_1)
        self.assertEqual(view["picker"]["excluded_ids"], [])

        self.store.toolkit_picker("teacher_1", {"class_id": self.class_1, "action": "exclude", "student_id": self.s1_1})
        reset = self.store.toolkit_picker("teacher_1", {"class_id": self.class_1, "action": "reset"})
        self.assertEqual(reset["excluded_ids"], [])

        # A student from another class cannot be picked / excluded.
        with self.assertRaises(EssayError) as ctx:
            self.store.toolkit_picker("teacher_1", {"class_id": self.class_1, "action": "exclude", "student_id": self.s2_1})
        self.assertEqual(ctx.exception.status, 403)

    def test_07_local_reads_do_not_write(self):
        self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "start", "duration_seconds": 300})
        baseline_audits = self._audit_count()

        with self.store.connection() as db:
            rev_before = db.execute("SELECT revision FROM class_tool_timers WHERE class_id=?", (self.class_1,)).fetchone()[0]

        for _ in range(25):
            self.store.get_toolkit_state("teacher_1", self.class_1)
            self.store.get_toolkit_state(self.s1_1)

        with self.store.connection() as db:
            rev_after = db.execute("SELECT revision FROM class_tool_timers WHERE class_id=?", (self.class_1,)).fetchone()[0]
        self.assertEqual(rev_before, rev_after)
        self.assertEqual(self._audit_count(), baseline_audits)

    def test_08_local_synthetic_old_version_migration(self):
        # Seed a toolkit row so we can prove existing data survives the upgrade.
        self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "start", "duration_seconds": 300})

        # Simulate a pre-1B database: toolkit tables absent, schema one below.
        with self.store.connection() as db:
            db.executescript("""
                DROP TABLE class_tool_timers;
                DROP TABLE class_focus_guides;
                DROP TABLE class_boards;
                DROP TABLE class_pickers;
            """)
            db.execute("UPDATE schema_meta SET value='8' WHERE key='schema_version'")

        reopened = EssayService(self.db_path)
        with reopened.connection() as db:
            names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table in ("class_tool_timers", "class_focus_guides", "class_boards", "class_pickers"):
                self.assertIn(table, names)
            # Existing domain data is preserved.
            self.assertEqual(db.execute("SELECT COUNT(*) FROM users").fetchone()[0], 5)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM class_members").fetchone()[0], 3)
            version = db.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0]
            self.assertEqual(str(version), "9")

        # Recreated toolkit state starts clean but is fully functional.
        view = reopened.get_toolkit_state("teacher_1", self.class_1)
        self.assertEqual(view["timer"]["state"], "idle")
        self.assertEqual(view["class_name"], "5학년 1반")
        # A pre-upgrade backup snapshot was produced.
        backups = list((Path(self.temp.name) / "backups").glob("*before-schema*.sqlite3"))
        self.assertTrue(backups)

    def test_09_local_timer_does_not_disturb_essay_autosave(self):
        problem = self.store.problem("teacher_1", {
            "problem": {"title": "타이머 중 답안", "subject": "과학", "body": "왜 그럴까요?",
                        "model_answer": "증발"},
            "rubrics": [{"label": "근거", "max_score": 5}],
        })
        assignment_id = self.store.assignment("teacher_1", {
            "class_id": self.class_1, "problem_id": problem["id"],
        })["id"]

        save1 = self.store.save(self.s1_1, {
            "assignment_id": assignment_id, "body": "첫 저장", "expected_version": 0, "submit": False,
        })
        version = save1["version"]

        self.store.toolkit_timer("teacher_1", {"class_id": self.class_1, "action": "start", "duration_seconds": 600})
        self.store.toolkit_focus("teacher_1", {"class_id": self.class_1, "action": "publish", "message": "집중"})

        # Auto-save keeps working while the timer runs.
        save2 = self.store.save(self.s1_1, {
            "assignment_id": assignment_id, "body": "타이머 중 두 번째 저장", "expected_version": version, "submit": False,
        })
        self.assertEqual(save2["version"], version + 1)

        # Edit-conflict handling is preserved during the timer.
        with self.assertRaises(EssayError) as ctx:
            self.store.save(self.s1_1, {
                "assignment_id": assignment_id, "body": "충돌 유발", "expected_version": version, "submit": False,
            })
        self.assertEqual(ctx.exception.status, 409)

        detail = self.store.detail(self.s1_1, assignment_id)
        self.assertEqual(detail["version"]["body"], "타이머 중 두 번째 저장")
        self.assertEqual(self.store.get_toolkit_state("teacher_1", self.class_1)["timer"]["state"], "running")


# ==============================================================================
# Cloud Firestore Tests
# ==============================================================================

class CloudClassroomToolkitTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.service = ClassroomToolkitService(self.identity, object())

        self.db.collection("teachers").document("teacher_uid_1").set({
            "id": "teacher_1", "uid": "teacher_uid_1", "name": "클라우드 교사 1", "active": True,
        })
        self.db.collection("teachers").document("teacher_uid_2").set({
            "id": "teacher_2", "uid": "teacher_uid_2", "name": "클라우드 교사 2", "active": True,
        })
        self.db.collection("classes").document("class_1").set({
            "id": "class_1", "name": "5학년 1반", "owner_id": "teacher_1", "active": True,
        })
        self.db.collection("classes").document("class_2").set({
            "id": "class_2", "name": "5학년 2반", "owner_id": "teacher_2", "active": True,
        })
        for sid, name in (("student_1_1", "클라우드 김하나"), ("student_1_2", "클라우드 이둘"), ("student_2_1", "클라우드 박셋")):
            self.db.collection("students").document(sid).set({"id": sid, "name": name, "active": True})
        self.db.collection("classMemberships").document("class_1__student_1_1").set({
            "class_id": "class_1", "student_id": "student_1_1", "active": True, "number": "1"})
        self.db.collection("classMemberships").document("class_1__student_1_2").set({
            "class_id": "class_1", "student_id": "student_1_2", "active": True, "number": "2"})
        self.db.collection("classMemberships").document("class_2__student_2_1").set({
            "class_id": "class_2", "student_id": "student_2_1", "active": True, "number": "1"})

        self.t1_actor = {"id": "teacher_uid_1", "role": "teacher"}
        self.t2_actor = {"id": "teacher_uid_2", "role": "teacher"}
        self.s1_1_actor = {"id": "student_1_1", "role": "student"}
        self.s1_2_actor = {"id": "student_1_2", "role": "student"}
        self.s2_1_actor = {"id": "student_2_1", "role": "student"}

    def test_10_cloud_two_teacher_two_class_isolation(self):
        self.service.toolkit_timer(self.t1_actor, {"class_id": "class_1", "action": "start", "duration_seconds": 300})
        self.service.toolkit_focus(self.t1_actor, {"class_id": "class_1", "action": "publish", "message": "1반 집중"})
        self.service.toolkit_board(self.t1_actor, {"class_id": "class_1", "action": "save",
                                                   "strokes": [{"points": [[0.1, 0.1], [0.2, 0.2]], "mode": "pen"}]})

        view2 = self.service.get_toolkit_state(self.t2_actor, "class_2")
        self.assertEqual(view2["timer"]["state"], "idle")
        self.assertFalse(view2["focus"]["active"])
        self.assertEqual(view2["board"]["strokes"], [])

        for call in (
            lambda: self.service.get_toolkit_state(self.t2_actor, "class_1"),
            lambda: self.service.toolkit_timer(self.t2_actor, {"class_id": "class_1", "action": "start", "duration_seconds": 60}),
            lambda: self.service.toolkit_focus(self.t2_actor, {"class_id": "class_1", "action": "publish", "message": "x"}),
            lambda: self.service.toolkit_board(self.t2_actor, {"class_id": "class_1", "action": "clear"}),
            lambda: self.service.toolkit_picker(self.t2_actor, {"class_id": "class_1", "action": "reset"}),
        ):
            with self.assertRaises(IdentityError) as ctx:
                call()
            self.assertEqual(ctx.exception.status, 403)

        view1 = self.service.get_toolkit_state(self.t1_actor, "class_1")
        self.assertEqual(view1["timer"]["state"], "running")
        self.assertTrue(view1["focus"]["active"])
        self.assertEqual(len(view1["board"]["strokes"]), 1)

    def test_11_cloud_student_subset_and_control_denied(self):
        self.service.toolkit_timer(self.t1_actor, {"class_id": "class_1", "action": "start", "duration_seconds": 300})
        self.service.toolkit_focus(self.t1_actor, {"class_id": "class_1", "action": "publish", "message": "조용히 읽기"})
        self.service.toolkit_picker(self.t1_actor, {"class_id": "class_1", "action": "exclude", "student_id": "student_1_2"})

        views = self.service.get_toolkit_state(self.s1_1_actor)
        self.assertEqual([v["class_id"] for v in views], ["class_1"])
        self.assertNotIn("board", views[0])
        self.assertNotIn("picker", views[0])
        self.assertEqual(views[0]["timer"]["state"], "running")
        self.assertEqual(views[0]["focus"]["message"], "조용히 읽기")

        for call in (
            lambda: self.service.toolkit_timer(self.s1_1_actor, {"class_id": "class_1", "action": "start", "duration_seconds": 60}),
            lambda: self.service.toolkit_focus(self.s1_1_actor, {"class_id": "class_1", "action": "clear"}),
            lambda: self.service.toolkit_board(self.s1_1_actor, {"class_id": "class_1", "action": "clear"}),
            lambda: self.service.toolkit_picker(self.s1_1_actor, {"class_id": "class_1", "action": "reset"}),
        ):
            with self.assertRaises(IdentityError) as ctx:
                call()
            self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self.service.get_toolkit_state(self.s2_1_actor, "class_1")
        self.assertEqual(ctx.exception.status, 403)

        other = self.service.get_toolkit_state(self.s2_1_actor)
        self.assertEqual([v["class_id"] for v in other], ["class_2"])
        self.assertFalse(other[0]["focus"]["active"])

    def test_12_cloud_timer_lifecycle_and_conflict(self):
        started = self.service.toolkit_timer(self.t1_actor, {
            "class_id": "class_1", "action": "start", "duration_seconds": 300, "expected_revision": 1,
        })
        self.assertEqual(started["state"], "running")
        self.assertEqual(started["revision"], 2)

        with self.assertRaises(IdentityError) as ctx:
            self.service.toolkit_timer(self.t1_actor, {"class_id": "class_1", "action": "pause", "expected_revision": 1})
        self.assertEqual(ctx.exception.status, 409)

        paused = self.service.toolkit_timer(self.t1_actor, {"class_id": "class_1", "action": "pause", "expected_revision": 2})
        self.assertEqual(paused["state"], "paused")

        resumed = self.service.toolkit_timer(self.t1_actor, {"class_id": "class_1", "action": "resume", "expected_revision": 3})
        self.assertEqual(resumed["state"], "running")

        stopped = self.service.toolkit_timer(self.t1_actor, {"class_id": "class_1", "action": "stop", "expected_revision": 4})
        self.assertEqual(stopped["state"], "idle")

        with self.assertRaises(IdentityError) as ctx:
            self.service.toolkit_timer(self.t1_actor, {"class_id": "class_1", "action": "start", "duration_seconds": 0})
        self.assertEqual(ctx.exception.status, 400)

    def test_13_cloud_timer_revision_race_is_atomic(self):
        started = self.service.toolkit_timer(self.t1_actor, {"class_id": "class_1", "action": "start", "duration_seconds": 300})
        self.assertEqual(started["revision"], 2)

        initial_logs = len(list(self.db.collection("auditLogs").stream()))
        competing_called = [False]

        def competing_action():
            if not competing_called[0]:
                competing_called[0] = True
                # Competitor pauses first, moving revision 2 -> 3.
                self.service.toolkit_timer(self.t1_actor, {
                    "class_id": "class_1", "action": "pause", "expected_revision": 2,
                })

        self.db.before_commit = competing_action

        # Our stop reads revision 2, competitor bumps to 3 right before commit,
        # the transaction retries, sees revision 3 != expected 2, and raises 409
        # without writing anything.
        with self.assertRaises(IdentityError) as ctx:
            self.service.toolkit_timer(self.t1_actor, {
                "class_id": "class_1", "action": "stop", "expected_revision": 2,
            })
        self.assertEqual(ctx.exception.status, 409)

        # Exactly one new audit log (from the competitor); the aborted attempt wrote none.
        post_logs = list(self.db.collection("auditLogs").stream())
        self.assertEqual(len(post_logs), initial_logs + 1)
        self.assertEqual(post_logs[-1].to_dict()["action"], "toolkit_timer_pause")
        # Timer is still the competitor's paused state, not stopped.
        self.assertEqual(self.service.get_toolkit_state(self.t1_actor, "class_1")["timer"]["state"], "paused")

    def test_14_cloud_focus_expiry_and_clear(self):
        published = self.service.toolkit_focus(self.t1_actor, {
            "class_id": "class_1", "action": "publish", "message": "만료", "duration_seconds": 60,
        })
        self.assertTrue(published["active"])
        revision = published["revision"]

        # Age the document directly to simulate a passed end time (no service write).
        self.db.collection("focusGuides")._docs["class_1"]["ends_at"] = datetime(2000, 1, 1, tzinfo=timezone.utc)
        audits_before = len(list(self.db.collection("auditLogs").stream()))

        view = self.service.get_toolkit_state(self.t1_actor, "class_1")
        self.assertFalse(view["focus"]["active"])
        self.assertEqual(view["focus"]["seconds_left"], 0)
        self.assertEqual(view["focus"]["revision"], revision)
        self.assertEqual(len(list(self.db.collection("auditLogs").stream())), audits_before)

        cleared = self.service.toolkit_focus(self.t1_actor, {"class_id": "class_1", "action": "clear"})
        self.assertFalse(cleared["active"])

    def test_15_cloud_board_and_picker(self):
        saved = self.service.toolkit_board(self.t1_actor, {
            "class_id": "class_1", "action": "save",
            "strokes": [{"points": [[0.1, 0.1], [0.2, 0.2]], "mode": "pen", "color": "#2563eb", "width": 5},
                        {"points": [[0.4, 0.4]], "mode": "weird", "color": "#zzz", "width": "x"}],
        })
        self.assertEqual(saved["strokes"][0]["color"], "#2563eb")
        self.assertEqual(saved["strokes"][1]["mode"], "pen")
        self.assertEqual(saved["strokes"][1]["color"], "#1f2937")

        with self.assertRaises(IdentityError) as ctx:
            self.service.toolkit_board(self.t1_actor, {"class_id": "class_1", "action": "save", "strokes": "nope"})
        self.assertEqual(ctx.exception.status, 400)

        cleared = self.service.toolkit_board(self.t1_actor, {"class_id": "class_1", "action": "clear"})
        self.assertEqual(cleared["strokes"], [])

        self.service.toolkit_picker(self.t1_actor, {"class_id": "class_1", "action": "exclude", "student_id": "student_1_1"})
        view = self.service.get_toolkit_state(self.t1_actor, "class_1")
        self.assertEqual(view["picker"]["excluded_ids"], ["student_1_1"])
        roster = {m["id"]: m for m in view["picker"]["roster"]}
        self.assertTrue(roster["student_1_1"]["excluded"])

        picked = self.service.toolkit_picker(self.t1_actor, {"class_id": "class_1", "action": "record", "student_id": "student_1_2"})
        self.assertEqual(picked["last_picked_id"], "student_1_2")

        with self.assertRaises(IdentityError) as ctx:
            self.service.toolkit_picker(self.t1_actor, {"class_id": "class_1", "action": "exclude", "student_id": "student_2_1"})
        self.assertEqual(ctx.exception.status, 403)

    def test_16_cloud_reads_never_write(self):
        self.service.toolkit_timer(self.t1_actor, {"class_id": "class_1", "action": "start", "duration_seconds": 300})
        revision_before = self.db.revision
        audits_before = len(list(self.db.collection("auditLogs").stream()))

        for _ in range(25):
            self.service.get_toolkit_state(self.t1_actor, "class_1")
            self.service.get_toolkit_state(self.s1_1_actor)

        self.assertEqual(self.db.revision, revision_before)
        self.assertEqual(len(list(self.db.collection("auditLogs").stream())), audits_before)

    def test_17_cloud_route_dispatch_and_origin(self):
        settings = type("Settings", (), {"public_origin": "https://school.kr"})()
        self.identity._sessions["t1_cookie"] = self.t1_actor
        self.identity._sessions["s1_cookie"] = self.s1_1_actor

        class MockHandler:
            def __init__(self, command, path, headers=None, body=None, cookie=""):
                self.command = command
                self.path = path
                self.headers = headers or {}
                self.body = body
                self._cookie = cookie
                self.status = None
                self.response = None

            def cookie_value(self):
                return self._cookie

            def read_json(self, limit):
                return self.body

            def send_json(self, status, payload):
                self.status = status
                self.response = payload

            def identity_error(self, err):
                status = getattr(err, "status", 500)
                code = getattr(err, "code", "SERVER_ERROR")
                self.send_json(status, {"error": str(err), "code": code})

        def dispatch(handler, path):
            return dispatch_classroom_toolkit_route(
                handler, path, settings=settings,
                identity_provider=lambda: self.identity,
                classroom_toolkit_provider=lambda: self.service,
            )

        # 1. Reject untrusted Origin on POST
        bad = MockHandler("POST", "/api/essay/toolkit-timer",
                          headers={"Origin": "https://attacker.com"},
                          body={"class_id": "class_1", "action": "start", "duration_seconds": 60},
                          cookie="t1_cookie")
        self.assertTrue(dispatch(bad, "/api/essay/toolkit-timer"))
        self.assertEqual(bad.status, 403)
        self.assertEqual(bad.response["code"], "ORIGIN_REJECTED")

        # 2. Allow valid Origin on POST
        good = MockHandler("POST", "/api/essay/toolkit-timer",
                           headers={"Origin": "https://school.kr"},
                           body={"class_id": "class_1", "action": "start", "duration_seconds": 60},
                           cookie="t1_cookie")
        self.assertTrue(dispatch(good, "/api/essay/toolkit-timer"))
        self.assertEqual(good.status, 200)
        self.assertEqual(good.response["state"], "running")

        # 3. Teacher GET toolkit-state names the class
        tget = MockHandler("GET", "/api/essay/toolkit-state?class_id=class_1", cookie="t1_cookie")
        self.assertTrue(dispatch(tget, "/api/essay/toolkit-state"))
        self.assertEqual(tget.status, 200)
        self.assertEqual(tget.response["class_id"], "class_1")
        self.assertEqual(tget.response["class_name"], "5학년 1반")

        # 4. Student GET returns only the viewable subset
        sget = MockHandler("GET", "/api/essay/toolkit-state", cookie="s1_cookie")
        self.assertTrue(dispatch(sget, "/api/essay/toolkit-state"))
        self.assertEqual(sget.status, 200)
        self.assertNotIn("board", sget.response[0])

        # 5. Unrelated action is not handled by this dispatcher
        unrelated = MockHandler("POST", "/api/essay/general-task-save", cookie="t1_cookie")
        self.assertFalse(dispatch(unrelated, "/api/essay/general-task-save"))


if __name__ == "__main__":
    unittest.main()
