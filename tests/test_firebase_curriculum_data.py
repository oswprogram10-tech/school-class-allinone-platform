"""Regression checks for the Firebase curriculum catalog and problem learning link.

Scope and safety
----------------
* The whole module runs only against the local ``demo-think-grow`` emulators.
  It is skipped unless BOTH ``FIREBASE_AUTH_EMULATOR_HOST`` and
  ``FIRESTORE_EMULATOR_HOST`` are present and the resolved project id starts
  is ``demo-think-grow``. A plain ``python -m unittest`` run therefore never contacts a
  real Firebase project.
* Every record here is synthetic: fixed vocabularies (``SYN-000``), generated
  ``@example.invalid`` emails, generated passwords. No real curriculum file,
  student name, answer, access code, key, or certificate is used.

Contract source of truth
------------------------
The expected behavior is taken from the legacy SQLite app and its accepted
tests, re-expressed over the HTTP contract recorded in
``cloud/PHASE3_CONTRACT_INVENTORY.md``:

* ``서버/essay_curriculum.py`` -- ``curriculum_preview`` / ``curriculum_import``
  / ``curriculum_search`` / ``curriculum_archive`` / ``save_learning_spec``.
* ``서버/essay_service.py``    -- ``problem`` (copy-on-write) and ``problem_data``.
* ``tests/test_essay_curriculum.py``, ``tests/test_essay_stage2.py`` -- accepted
  preview/import/hash/pagination/isolation behavior.
* ``cloud/assessment_data.py``, ``cloud/classroom_data.py``,
  ``cloud/api_server.py``      -- the current Firebase service/route pattern.

Endpoints exercised (teacher session required):
    POST /api/essay/curriculum-preview  -> {package, count, preview_hash, notice}
    POST /api/essay/curriculum-import   -> {id, created, count}
    POST /api/essay/curriculum-archive  -> {archived}
    GET  /api/essay/curriculum          -> {releases, standards, total, offset, next_offset}
    POST /api/essay/problem  (with ``learning``) -> problem document with learning.standards

Each test removes and verifies its own synthetic records, including student
Auth users. Storage failures, maximum-size packages and concurrent imports are
checked against the real demo emulators.
"""
import json
from concurrent.futures import ThreadPoolExecutor
import os
import secrets
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.cookies import SimpleCookie
from types import SimpleNamespace
from unittest.mock import patch

from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings


REVIEW_KEYS = ("alignment", "language", "evidence", "fairness")
PAGE_SIZE = 100  # Legacy curriculum_search uses LIMIT 100 per page.
EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST")


def _emulator_settings():
    if not all(os.environ.get(name) for name in EMULATOR_VARIABLES):
        return None
    try:
        settings = Settings.load()
    except ValueError:
        return None
    if settings.mode != "emulator" or settings.project_id != "demo-think-grow":
        return None
    return settings


EMULATOR_SETTINGS = _emulator_settings()
EMULATOR_REASON = (
    "Firebase curriculum regression tests need the demo Auth+Firestore emulators "
    "(set FIREBASE_AUTH_EMULATOR_HOST and FIRESTORE_EMULATOR_HOST with demo-think-grow)"
)


def synthetic_package(count=1, edition="synthetic-1"):
    """A synthetic ``think-grow-curriculum/v1`` package with the base release keys."""
    return {
        "format": "think-grow-curriculum/v1",
        "release": {
            "title": "합성 교육과정 시험 자료",
            "edition": edition,
            "source_title": "공식 자료가 아닌 합성 원문",
            "source_url": "https://example.invalid/synthetic-source",
            "source_file_sha256": "a" * 64,
            "license_name": "합성 이용 조건",
            "license_url": "https://example.invalid/synthetic-license",
            "review_note": "교사만 볼 합성 검수 기록",
        },
        "standards": [
            {
                "code": f"SYN-{index:03d}",
                "body": f"합성 관찰 근거 {index}",
                "subject": "과학",
                "grade_band": "합성 학년군",
                "content_area": "관찰",
                "source_location": f"합성 문서 {index}쪽",
            }
            for index in range(count)
        ],
    }


def basic_problem():
    """Legacy basic problem bank payload without curriculum or student criteria."""
    return {
        "problem": {
            "title": "합성 기본 문제",
            "subject": "과학",
            "grade": "4",
            "unit": "물질의 상태",
            "body": "합성 본문",
            "evaluation_mode": "score",
            "show_hint": True,
            "char_limit": 500,
        },
        "rubrics": [{"label": "요소", "max_score": 5, "description": "기준",
                     "level_guide": {"5": "분명함"}}],
    }


def learning_problem(standard_id):
    """Problem payload that links one reviewed standard and passes the W08/W15 checks."""
    payload = {
        "problem": {
            "title": "합성 학습기준 문제",
            "subject": "과학",
            "grade": "4",
            "unit": "물질의 상태",
            "body": "관찰한 근거를 설명하세요.",
            "model_answer": "합성 모범답안",
            "hint": "합성 힌트",
            "evaluation_mode": "score",
            "show_hint": True,
            "teacher_memo": "합성 교사 메모",
            "char_limit": 500,
        },
        "rubrics": [{
            "label": "근거",
            "max_score": 2,
            "description": "합성 교사용 판단 근거",
            "level_guide": {"0": "미흡", "2": "완성"},
            "student_description": "내가 관찰한 것과 생각을 연결해 보아요.",
        }],
        "learning": {
            "standard_ids": [standard_id],
            "review": {key: True for key in REVIEW_KEYS},
        },
    }
    return payload


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class FirebaseCurriculumDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = EMULATOR_SETTINGS
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = "http://127.0.0.1:" + str(cls.server.server_port)

    def setUp(self):
        self.teachers = []
        self.addCleanup(self._cleanup)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)

    # ------------------------------------------------------------------ helpers
    def call(self, path, method="GET", payload=None, cookie=None, origin=None):
        headers = {}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
            headers["Origin"] = self.settings.public_origin if origin is None else origin
        if cookie:
            headers["Cookie"] = "__session=" + cookie
        request = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=45) as response:
                return response.status, self._json(response.read()), response.headers
        except urllib.error.HTTPError as error:
            return error.code, self._json(error.read()), error.headers

    @staticmethod
    def _json(body):
        try:
            return json.loads(body)
        except (ValueError, UnicodeDecodeError):
            return {}

    @staticmethod
    def _cookie(headers):
        cookie = SimpleCookie()
        cookie.load(headers.get("Set-Cookie", ""))
        return cookie["__session"].value if "__session" in cookie else ""

    @staticmethod
    def _query(**values):
        return "?" + urllib.parse.urlencode({key: value for key, value in values.items() if value != ""})

    def register_teacher(self, label):
        email = f"{label}-{uuid.uuid4().hex}@example.invalid"
        password = "Synthetic-Password-" + secrets.token_urlsafe(9) + "!"
        status, data, _ = self.call("/api/essay/register", "POST",
                                    {"name": f"합성 {label}", "login": email, "password": password})
        self.assertEqual(status, 201, data)
        teacher = {"email": email, "password": password, "id": data["id"], "cookie": ""}
        self.teachers.append(teacher)
        status, data, headers = self.call("/api/essay/login", "POST",
                                          {"login": email, "password": password})
        self.assertEqual(status, 200, data)
        cookie = self._cookie(headers)
        self.assertTrue(cookie, "teacher login must set an __session cookie")
        teacher["cookie"] = cookie
        return teacher

    def create_class(self, teacher):
        status, data, _ = self.call("/api/essay/class", "POST",
                                    {"name": "합성 4학년 1반", "grade": "4", "section": "1"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def create_student(self, teacher, class_id):
        status, data, _ = self.call("/api/essay/student", "POST",
                                    {"class_id": class_id, "name": "합성 학생", "number": "01"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertNotIn("code_hash", data)
        return data

    def import_package(self, teacher, package):
        status, preview, _ = self.call("/api/essay/curriculum-preview", "POST",
                                       {"package": package}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, f"curriculum-preview failed (route wired?): {preview}")
        for field in ("package", "preview_hash", "count"):
            self.assertIn(field, preview)
        status, result, _ = self.call("/api/essay/curriculum-import", "POST",
                                      {"package": preview["package"],
                                       "preview_hash": preview["preview_hash"],
                                       "reviewed": True},
                                      cookie=teacher["cookie"])
        self.assertEqual(status, 200, f"curriculum-import failed (route wired?): {result}")
        return result

    def search(self, teacher, **params):
        path = "/api/essay/curriculum" + (self._query(**params) if params else "")
        status, data, _ = self.call(path, cookie=teacher["cookie"])
        self.assertEqual(status, 200, f"curriculum search failed (route wired?): {data}")
        for field in ("releases", "standards", "total", "offset"):
            self.assertIn(field, data)
        return data

    # -------------------------------------------------------------------- tests
    def test_curriculum_route_contract_origin_auth_and_fallback(self):
        status, data, headers = self.call("/api/essay/curriculum")
        self.assertEqual(status, 401, data)
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("Cache-Control"), "no-store")

        status, data, headers = self.call(
            "/api/essay/curriculum-preview", "POST", {}, origin="https://unexpected.invalid")
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ORIGIN_REJECTED")
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")

        # Preserve the existing migration-pending fallback for unsupported methods.
        status, data, _ = self.call("/api/essay/curriculum", "PUT", {})
        self.assertEqual(status, 503, data)
        self.assertEqual(data.get("code"), "CLOUD_DATA_MIGRATION_PENDING")

    def test_curriculum_requires_teacher_session_and_isolates_teachers(self):
        status, data, _ = self.call("/api/essay/curriculum")
        self.assertEqual(status, 401, f"curriculum search must require a teacher session: {data}")
        status, data, _ = self.call("/api/essay/curriculum-preview", "POST",
                                    {"package": synthetic_package()})
        self.assertEqual(status, 401, f"curriculum preview must require a teacher session: {data}")

        teacher_a = self.register_teacher("cur-a")
        teacher_b = self.register_teacher("cur-b")
        self.import_package(teacher_a, synthetic_package())

        mine = self.search(teacher_a, query="SYN")
        self.assertEqual(mine["total"], 1)
        self.assertEqual({row["code"] for row in mine["standards"]}, {"SYN-000"})

        theirs = self.search(teacher_b, query="SYN")
        self.assertEqual(theirs["total"], 0, "a teacher must not read another teacher's catalog")
        self.assertNotIn("SYN-000", json.dumps(theirs, ensure_ascii=False))

        status, data, _ = self.call("/api/essay/curriculum-archive", "POST",
                                    {"id": self.search(teacher_a, query="SYN")["releases"][0]["id"],
                                     "archived": True},
                                    cookie=teacher_b["cookie"])
        self.assertEqual(status, 403, f"a teacher must not archive another teacher's release: {data}")

        # A student session is authenticated but not a teacher session.
        room = self.create_class(teacher_a)
        student = self.create_student(teacher_a, room["id"])
        status, data, headers = self.call("/api/essay/login", "POST",
                                          {"login": student["login"], "password": student["code"]})
        self.assertEqual(status, 200, data)
        student_cookie = self._cookie(headers)
        self.assertTrue(student_cookie)
        status, data, _ = self.call("/api/essay/curriculum?query=SYN", cookie=student_cookie)
        self.assertEqual(status, 403, f"a student must not read the teacher catalog: {data}")
        status, data, _ = self.call("/api/essay/curriculum-preview", "POST",
                                    {"package": synthetic_package()}, cookie=student_cookie)
        self.assertEqual(status, 403, f"a student must not preview a catalog: {data}")

    def test_preview_is_non_mutating_and_hash_binds_imported_content(self):
        teacher = self.register_teacher("hash")
        package = synthetic_package(count=3)

        status, preview, _ = self.call("/api/essay/curriculum-preview", "POST",
                                       {"package": package}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, f"curriculum-preview failed (route wired?): {preview}")
        self.assertEqual(preview["count"], 3)
        self.assertTrue(preview["preview_hash"])
        self.assertEqual(self.search(teacher)["total"], 0, "preview must not persist a catalog")

        # Import without an explicit review confirmation is refused.
        status, data, _ = self.call("/api/essay/curriculum-import", "POST",
                                    {"package": preview["package"],
                                     "preview_hash": preview["preview_hash"]},
                                    cookie=teacher["cookie"])
        self.assertIn(status, (400, 409), f"unreviewed import must be refused: {data}")

        # Content changed after preview keeps the old hash, so import must be refused.
        changed = json.loads(json.dumps(preview["package"]))
        changed["standards"][0]["body"] = "미리보기 이후 바뀐 합성 본문"
        status, data, _ = self.call("/api/essay/curriculum-import", "POST",
                                    {"package": changed, "preview_hash": preview["preview_hash"],
                                     "reviewed": True},
                                    cookie=teacher["cookie"])
        self.assertIn(status, (400, 409), f"changed content must not import under a stale hash: {data}")

        # A simply wrong hash is refused.
        status, data, _ = self.call("/api/essay/curriculum-import", "POST",
                                    {"package": preview["package"], "preview_hash": "0" * 64,
                                     "reviewed": True},
                                    cookie=teacher["cookie"])
        self.assertIn(status, (400, 409), f"a mismatched hash must be refused: {data}")

        self.assertEqual(self.search(teacher)["total"], 0,
                         "a refused import must not partially persist a release")

        first = self.import_package(teacher, package)
        self.assertTrue(first.get("created"))
        second = self.import_package(teacher, package)
        self.assertEqual(first["id"], second["id"], "re-importing the same file is idempotent")
        self.assertFalse(second.get("created"))
        self.assertEqual(self.search(teacher)["total"], 3)

    def test_search_filters_and_pagination_follow_legacy_contract(self):
        teacher = self.register_teacher("search")
        self.import_package(teacher, synthetic_package(count=101, edition="synthetic-1"))

        page = self.search(teacher)
        self.assertEqual(page["total"], 101)
        self.assertEqual(len(page["standards"]), PAGE_SIZE)
        self.assertEqual(page["next_offset"], PAGE_SIZE)
        tail = self.search(teacher, offset=str(PAGE_SIZE))
        self.assertEqual(len(tail["standards"]), 1)
        self.assertIsNone(tail["next_offset"])

        self.assertEqual(self.search(teacher, query="SYN-100")["total"], 1)
        self.assertEqual(self.search(teacher, subject="수학")["total"], 0)
        self.assertEqual(self.search(teacher, subject="과학")["total"], 101)
        self.assertEqual(self.search(teacher, grade_band="합성 학년군")["total"], 101)
        self.assertEqual(self.search(teacher, grade_band="다른 학년군")["total"], 0)

        self.import_package(teacher, synthetic_package(count=1, edition="synthetic-2"))
        versions = self.search(teacher, query="SYN-000")
        self.assertEqual(len(versions["releases"]), 2, "each reviewed edition is kept as a release")

    def test_import_and_archive_failures_leave_no_partial_state(self):
        teacher_a = self.register_teacher("atomic-a")
        teacher_b = self.register_teacher("atomic-b")
        package = synthetic_package(count=2)

        status, preview, _ = self.call("/api/essay/curriculum-preview", "POST",
                                       {"package": package}, cookie=teacher_a["cookie"])
        self.assertEqual(status, 200, preview)
        tampered = json.loads(json.dumps(preview["package"]))
        tampered["standards"].append({
            "code": "SYN-999", "body": "합성 덧붙임", "subject": "과학",
            "grade_band": "합성 학년군", "content_area": "관찰", "source_location": "합성 문서",
        })
        status, data, _ = self.call("/api/essay/curriculum-import", "POST",
                                    {"package": tampered, "preview_hash": preview["preview_hash"],
                                     "reviewed": True},
                                    cookie=teacher_a["cookie"])
        self.assertIn(status, (400, 409), f"a tampered package must be refused: {data}")
        self.assertEqual(self.search(teacher_a)["total"], 0,
                         "a refused import must leave neither a release nor its standards")

        release = self.import_package(teacher_a, package)
        self.assertEqual(self.search(teacher_a)["total"], 2)

        status, data, _ = self.call("/api/essay/curriculum-archive", "POST",
                                    {"id": release["id"], "archived": True}, cookie=teacher_b["cookie"])
        self.assertEqual(status, 403, f"non-owner archive must be refused: {data}")
        self.assertEqual(self.search(teacher_a)["total"], 2, "a refused archive must not mutate")

        status, data, _ = self.call("/api/essay/curriculum-archive", "POST",
                                    {"id": "0" * 32, "archived": True}, cookie=teacher_a["cookie"])
        self.assertGreaterEqual(status, 400, f"archiving an unknown release must fail: {data}")
        self.assertEqual(self.search(teacher_a)["total"], 2)

        status, data, _ = self.call("/api/essay/curriculum-archive", "POST",
                                    {"id": release["id"], "archived": True}, cookie=teacher_a["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(self.search(teacher_a)["total"], 0, "archived releases leave the search set")

    def test_problem_learning_link_is_preserved_and_owner_scoped(self):
        teacher_a = self.register_teacher("link-a")
        teacher_b = self.register_teacher("link-b")
        release = self.import_package(teacher_a, synthetic_package(count=1))
        standards = self.search(teacher_a)["standards"]
        self.assertEqual(len(standards), 1)
        standard_id = standards[0]["id"]

        status, created, _ = self.call("/api/essay/problem", "POST",
                                       learning_problem(standard_id), cookie=teacher_a["cookie"])
        self.assertEqual(status, 200, f"a problem with a reviewed learning link must save: {created}")
        self.assertIn("learning", created)
        self.assertEqual(created["learning"]["standards"][0]["code"], "SYN-000")

        status, listed, _ = self.call("/api/essay/problems", cookie=teacher_a["cookie"])
        self.assertEqual(status, 200, listed)
        stored = next(row for row in listed if row["id"] == created["id"])
        self.assertEqual(stored["learning"]["standards"][0]["id"], standard_id,
                         "the linked standard id must survive the round trip")

        omitted = basic_problem()
        omitted["problem"]["id"] = created["id"]
        status, data, _ = self.call("/api/essay/problem", "POST", omitted, teacher_a["cookie"])
        self.assertEqual(status, 409, data)
        self.assertEqual(data["code"], "CURRICULUM_SPEC_REQUIRED")
        revision = learning_problem(standard_id)
        revision["problem"].update(id=created["id"], title="합성 개정 문제")
        revision["learning"]["scaffold"] = {"keywords": ["관찰"], "approved": True,
                                              "teacher_memo": "합성 비계 검수 기록"}
        status, revised, _ = self.call("/api/essay/problem", "POST", revision, teacher_a["cookie"])
        self.assertEqual(status, 200, revised)
        self.assertNotEqual(revised["id"], created["id"])
        self.assertEqual(revised["version"], 2)
        self.assertEqual(revised["learning"]["scaffold"]["keywords"], ["관찰"])
        self.assertEqual(revised["rubrics"][0]["student_description"], revision["rubrics"][0]["student_description"])
        from cloud.identity import IdentityService
        old = IdentityService(self.settings).db.collection("problems").document(created["id"]).get().to_dict()
        self.assertEqual(old["status"], "archived")
        self.assertEqual(old["superseded_by"], revised["id"])
        self.assertEqual(old["learning"], created["learning"])

        mismatch = learning_problem(standard_id)
        mismatch["problem"]["subject"] = "수학"
        status, data, _ = self.call("/api/essay/problem", "POST", mismatch, teacher_a["cookie"])
        self.assertEqual(status, 400, data)
        for invalid_id in ("", "bad/id"):
            status, data, _ = self.call("/api/essay/problem", "POST", learning_problem(invalid_id), teacher_a["cookie"])
            self.assertEqual(status, 400, data)

        # Another teacher may not link a standard they did not review.
        status, data, _ = self.call("/api/essay/problem", "POST",
                                    learning_problem(standard_id), cookie=teacher_b["cookie"])
        self.assertEqual(status, 403, f"a foreign standard must be refused: {data}")
        status, other, _ = self.call("/api/essay/problems", cookie=teacher_b["cookie"])
        self.assertEqual(other, [], "a teacher must not see another teacher's linked problem")

        # An archived release can no longer back a new problem.
        status, data, _ = self.call("/api/essay/curriculum-archive", "POST",
                                    {"id": release["id"], "archived": True}, cookie=teacher_a["cookie"])
        self.assertEqual(status, 200, data)
        status, data, _ = self.call("/api/essay/problem", "POST",
                                    learning_problem(standard_id), cookie=teacher_a["cookie"])
        self.assertIn(status, (400, 403, 409), f"an archived standard must not be newly linked: {data}")

    def test_existing_teacher_class_and_basic_problem_bank_still_work(self):
        teacher = self.register_teacher("regression")

        status, data, _ = self.call("/api/essay/session", cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertEqual(data["role"], "teacher")

        room = self.create_class(teacher)
        status, classes, _ = self.call("/api/essay/classes", cookie=teacher["cookie"])
        self.assertEqual(status, 200, classes)
        self.assertIn(room["id"], {row["id"] for row in classes})

        status, problem, _ = self.call("/api/essay/problem", "POST", basic_problem(),
                                       cookie=teacher["cookie"])
        self.assertEqual(status, 200, f"the basic problem bank must keep working: {problem}")
        self.assertEqual(problem["version"], 1)
        self.assertNotIn("learning", problem)

        status, listed, _ = self.call("/api/essay/problems", cookie=teacher["cookie"])
        self.assertEqual(status, 200, listed)
        self.assertIn(problem["id"], {row["id"] for row in listed})
        status, data, _ = self.call("/api/essay/curriculum-preview", "POST",
            {"package": synthetic_package()}, teacher["cookie"], origin="https://unexpected.invalid")
        self.assertEqual(status, 403, data)
        self.assertEqual(data["code"], "ORIGIN_REJECTED")
        for path in ("game-event", "game-reflection-assign", "ai-promise-save"):
            status, data, _ = self.call("/api/essay/" + path, "POST", {}, teacher["cookie"])
            # Implemented extensions now reject an incomplete request instead of
            # reporting that the whole route is not migrated.
            self.assertEqual(status, 400, data)
            self.assertEqual(data["code"], "INVALID_REQUEST")
            status, data, _ = self.call("/api/essay/" + path, "POST", {},
                teacher["cookie"], origin="https://unexpected.invalid")
            self.assertEqual(status, 403, data)
            self.assertEqual(data["code"], "ORIGIN_REJECTED")
        status, cloned, _ = self.call("/api/essay/lesson-template-clone", "POST",
                                     {}, teacher["cookie"])
        self.assertEqual(status, 200, cloned)
        from cloud.identity import IdentityService
        template_ref = IdentityService(self.settings).db.collection("lessonTemplates").document(cloned["id"])
        self.addCleanup(template_ref.delete)
        self.assertEqual(template_ref.get().to_dict()["created_by"], teacher["id"])
        status, data, _ = self.call("/readyz")
        self.assertEqual(status, 503, data)
        self.assertFalse(data["ready"])

    def test_maximum_package_and_failed_commits_are_atomic(self):
        from google.cloud.firestore_v1.transaction import Transaction
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        teacher = self.register_teacher("atomic-storage")
        package = synthetic_package(count=500)
        status, preview, _ = self.call("/api/essay/curriculum-preview", "POST",
                                       {"package": package}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, preview)
        payload = {"package": preview["package"], "preview_hash": preview["preview_hash"], "reviewed": True}
        with patch.object(Transaction, "_commit", side_effect=RuntimeError("synthetic commit failure")):
            status, data, _ = self.call("/api/essay/curriculum-import", "POST", payload, teacher["cookie"])
        self.assertEqual(status, 503, data)
        self.assertEqual(self.search(teacher)["total"], 0)
        self.assertEqual(list(admin.db.collection("curriculumStandards").where(
            "owner_id", "==", teacher["id"]).stream()), [])
        self.assertEqual(list(admin.db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).where("action", "==", "curriculum_import").stream()), [])

        imported = self.import_package(teacher, package)
        release_ref = admin.db.collection("curriculumReleases").document(imported["id"])
        standards = list(admin.db.collection("curriculumStandards").where(
            "release_id", "==", imported["id"]).stream())
        self.assertEqual(len(standards), 500)
        with patch.object(Transaction, "_commit", side_effect=RuntimeError("synthetic archive failure")):
            status, data, _ = self.call("/api/essay/curriculum-archive", "POST",
                {"id": imported["id"], "archived": True}, teacher["cookie"])
        self.assertEqual(status, 503, data)
        self.assertFalse(release_ref.get().to_dict()["archived"])
        self.assertTrue(all(not row.to_dict()["archived"] for row in admin.db.get_all(
            [row.reference for row in standards])))
        self.assertEqual(list(admin.db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).where("action", "==", "curriculum_archive").stream()), [])
        for archived in (True, False):
            status, data, _ = self.call("/api/essay/curriculum-archive", "POST",
                {"id": imported["id"], "archived": archived}, teacher["cookie"])
            self.assertEqual(status, 200, data)
            self.assertEqual(release_ref.get().to_dict()["archived"], archived)
            self.assertTrue(all(row.to_dict()["archived"] is archived for row in admin.db.get_all(
                [row.reference for row in standards])))

    def test_concurrent_import_creates_one_release_and_audit(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        teacher = self.register_teacher("concurrent")
        status, preview, _ = self.call("/api/essay/curriculum-preview", "POST",
                                       {"package": synthetic_package(count=3)}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, preview)
        payload = {"package": preview["package"], "preview_hash": preview["preview_hash"], "reviewed": True}
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(lambda _: self.call("/api/essay/curriculum-import", "POST",
                                                        payload, teacher["cookie"]), range(4)))
        for status, data, _ in replies:
            self.assertEqual(status, 200, data)
        self.assertEqual(len({data["id"] for _, data, _ in replies}), 1)
        self.assertEqual(sum(data["created"] for _, data, _ in replies), 1)
        self.assertEqual(self.search(teacher)["total"], 3)
        self.assertEqual(len(list(admin.db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).where("action", "==", "curriculum_import").stream())), 1)

    def test_existing_random_release_identity_is_preserved_on_reimport(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        teacher = self.register_teacher("legacy-id")
        package = synthetic_package(count=2)
        imported = self.import_package(teacher, package)
        old_ref = admin.db.collection("curriculumReleases").document(imported["id"])
        legacy_id = uuid.uuid4().hex
        legacy_ref = admin.db.collection("curriculumReleases").document(legacy_id)
        document = old_ref.get().to_dict()
        document["id"] = legacy_id
        standards = list(admin.db.collection("curriculumStandards").where(
            "release_id", "==", imported["id"]).stream())
        batch = admin.db.batch()
        batch.create(legacy_ref, document)
        for row in standards:
            batch.update(row.reference, {"release_id": legacy_id})
        for row in admin.db.collection("auditLogs").where("actor_id", "==", teacher["id"]).where(
                "target_id", "==", imported["id"]).stream():
            batch.update(row.reference, {"target_id": legacy_id})
        batch.delete(old_ref)
        batch.commit()
        repeated = self.import_package(teacher, package)
        self.assertEqual(repeated, {"id": legacy_id, "created": False, "count": 2})
        self.assertEqual(legacy_ref.get().to_dict(), document)
        self.assertFalse(old_ref.get().exists)
        self.assertEqual({row["id"] for row in self.search(teacher)["standards"]}, {row.id for row in standards})

    def test_server_write_conflict_rolls_back_release_standards_and_audit(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        teacher = self.register_teacher("conflict")
        conflict_id = uuid.uuid4().hex
        conflict = admin.db.collection("curriculumStandards").document(conflict_id)
        marker = {"owner_id": teacher["id"], "release_id": "synthetic-conflict", "kind": "synthetic"}
        conflict.create(marker)
        status, preview, _ = self.call("/api/essay/curriculum-preview", "POST",
                                       {"package": synthetic_package()}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, preview)
        with patch("cloud.curriculum_data.uuid.uuid4", return_value=SimpleNamespace(hex=conflict_id)):
            status, data, _ = self.call("/api/essay/curriculum-import", "POST",
                {"package": preview["package"], "preview_hash": preview["preview_hash"], "reviewed": True},
                teacher["cookie"])
        self.assertEqual(status, 503, data)
        self.assertEqual(conflict.get().to_dict(), marker)
        self.assertEqual(self.search(teacher)["releases"], [])
        self.assertEqual(len(list(admin.db.collection("curriculumStandards").where(
            "owner_id", "==", teacher["id"]).stream())), 1)
        self.assertEqual(list(admin.db.collection("auditLogs").where(
            "actor_id", "==", teacher["id"]).where("action", "==", "curriculum_import").stream()), [])

    def test_cleanup_removes_student_auth_catalog_class_and_problem(self):
        teacher = self.register_teacher("cleanup")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"])
        status, data, _ = self.call("/api/essay/login", "POST",
            {"login": student["login"], "password": student["code"]})
        self.assertEqual(status, 200, data)
        self.import_package(teacher, synthetic_package())
        status, data, _ = self.call("/api/essay/problem", "POST", basic_problem(), teacher["cookie"])
        self.assertEqual(status, 200, data)
        self._cleanup()  # Includes read-back checks for every document and Auth UID.
        self.assertEqual(self.teachers, [])

    # ------------------------------------------------------------------ cleanup
    def _cleanup(self):
        """Delete only records owned by this test's synthetic teachers; verify removal."""
        if not self.teachers:
            return
        from cloud.identity import IdentityService, _digest, _email_key
        admin = IdentityService(self.settings)
        refs, auth_uids, student_ids = {}, set(), set()

        def track(ref):
            refs[ref.path] = ref

        for teacher in self.teachers:
            email_key = _email_key(teacher["email"])
            snapshot = admin.db.collection("teacherEmails").document(email_key).get()
            uid = (snapshot.to_dict() or {}).get("uid") if snapshot.exists else None
            for collection, field in (("curriculumStandards", "owner_id"), ("curriculumReleases", "owner_id"),
                                      ("problems", "author_id"), ("auditLogs", "actor_id")):
                for row in admin.db.collection(collection).where(field, "==", teacher["id"]).stream():
                    track(row.reference)
            for room in admin.db.collection("classes").where("owner_id", "==", teacher["id"]).stream():
                track(room.reference)
                for member in admin.db.collection("classMemberships").where("class_id", "==", room.id).stream():
                    student_ids.add(member.to_dict()["student_id"])
                    track(member.reference)
                for grant in admin.db.collection("classTeacherGrants").where("class_id", "==", room.id).stream():
                    track(grant.reference)
            for collection, document_id in (("teachers", teacher.get("id")),
                                            ("teacherEmails", email_key),
                                            ("uidMappings", uid),
                                            ("teacherRecovery", uid)):
                if document_id:
                    track(admin.db.collection(collection).document(document_id))
            if uid:
                auth_uids.add(uid)
        for student_id in student_ids:
            ref = admin.db.collection("students").document(student_id)
            student = ref.get().to_dict() or {}
            track(ref)
            uid = student.get("uid", student_id)
            auth_uids.add(uid)
            track(admin.db.collection("uidMappings").document(uid))
            if student.get("login"):
                track(admin.db.collection("studentLogins").document(_digest(student["login"].casefold())))
            for member in admin.db.collection("classMemberships").where("student_id", "==", student_id).stream():
                track(member.reference)
        references = list(refs.values())
        for offset in range(0, len(references), 400):
            batch = admin.db.batch()
            for ref in references[offset:offset + 400]:
                batch.delete(ref)
            batch.commit()
        for uid in auth_uids:
            try:
                admin.auth.delete_user(uid, app=admin.app)
            except admin.auth.UserNotFoundError:
                pass  # A student may never have logged in to create an Auth user.
        if references:
            self.assertFalse(any(row.exists for row in admin.db.get_all(references)), "synthetic documents remain")
        for uid in auth_uids:
            with self.assertRaises(admin.auth.UserNotFoundError):
                admin.auth.get_user(uid, app=admin.app)
        self.teachers.clear()


if __name__ == "__main__":
    unittest.main()
