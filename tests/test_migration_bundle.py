"""Synthetic-only tests for the explicit local-to-online transfer contract."""
import copy
import base64
import io
import unittest
import zipfile

from cloud.migration import MigrationMixin, _digest


class DummyIdentity:
    def authorize_teacher_class(self, uid, class_id, action, roster=False):
        if (uid, class_id, action, roster) != ("uid-teacher", "online-class", "assign", True):
            raise AssertionError("unexpected authorization boundary")


class DummyClassroom:
    def list_students(self, actor, class_id):
        return [{"id": "online-student-1"}, {"id": "online-student-2"}]


class DummySnapshot:
    def __init__(self, data):
        self.exists = data is not None
        self._data = copy.deepcopy(data)

    def to_dict(self):
        return copy.deepcopy(self._data)


class DummyDocument:
    def __init__(self, collection, doc_id):
        self.collection = collection
        self.doc_id = doc_id

    def get(self):
        return DummySnapshot(self.collection.rows.get(self.doc_id))

    def set(self, data, merge=False):
        if merge:
            self.collection.rows.setdefault(self.doc_id, {}).update(copy.deepcopy(data))
        else:
            self.collection.rows[self.doc_id] = copy.deepcopy(data)


class DummyCollection:
    def __init__(self):
        self.rows = {}

    def document(self, doc_id):
        return DummyDocument(self, doc_id)


class DummyDb:
    def __init__(self):
        self.collections = {"migrationImports": DummyCollection()}

    def collection(self, name):
        return self.collections.setdefault(name, DummyCollection())


class DummyAssessment:
    def __init__(self):
        self.created = {}

    def create_assignment(self, actor, payload):
        if payload.get("draft") is not True:
            raise AssertionError("migration must only create private draft assignments")
        key = payload["_migration_key"]
        return {"id": self.created.setdefault(key, "online-assignment-1"), "status": "draft"}


class DummyGameService:
    def __init__(self):
        self.created = {}

    def inspect_submission(self, actor, payload):
        return {"title": "합성 게임", "version": "1.0.0",
                "manifest": {"runtime_type": "static"}}

    def submit_game_package(self, actor, payload):
        key = payload["_migration_key"]
        return {"id": self.created.setdefault(key, "online-game-submission-1"), "status": "pending_review"}


class MigrationPreviewHarness(MigrationMixin):
    identity = DummyIdentity()
    classroom = DummyClassroom()

    def __init__(self):
        self.db = DummyDb()
        self.assessment = DummyAssessment()
        self.created_problems = {}
        self.game_service_provider = None
        self.server_game_service_provider = None

    def _teacher(self, actor):
        if actor != {"id": "teacher-1", "role": "teacher"}:
            raise AssertionError("teacher authentication is required")
        return actor["id"]

    def _teacher_uid(self, actor):
        self._teacher(actor)
        return "uid-teacher"

    def preview_problem_package(self, actor, package):
        clean = copy.deepcopy(package)
        manifest = clean.pop("manifest")
        self.asserted = manifest["sha256"] == _digest(clean)
        return {"preview_hash": _digest({"actor": actor["id"], "package": clean}),
                "title": clean["problem"]["title"]}

    def import_problem_package(self, actor, payload):
        key = payload["_migration_key"]
        return {"id": self.created_problems.setdefault(key, "online-problem-1")}


def game_package():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", '{"schema_version":"1.0","id":"sample-game","name":"합성 게임","version":"1.0.0","category":"수학","description":"합성","runtime":{"type":"static","entry_file":"index.html","bundled_dependencies":true},"endpoints":{"student":"/index.html"},"transports":["http"],"permissions":{"scope_required":false,"allowed_roles":["student"]},"storage":{"persists_data":false}}')
        archive.writestr("index.html", "<!doctype html><title>합성</title>")
    return {"source_id": "sample-game", "title": "합성 게임", "version": "1.0.0",
            "runtime_type": "static", "package_base64": base64.b64encode(stream.getvalue()).decode("ascii")}


def package():
    return {
        "format": "think-grow-local-migration/v1",
        "created_at": "2026-10-21T00:00:00+00:00",
        "source": {"application": "생각쑥쑥", "class": {"id": "local-class", "name": "합성 학급"}},
        "students": [{"source_id": "local-student-1", "name": "합성 학생 1", "number": "1"}],
        "problems": [{"source_id": "local-problem-1", "problem": {
            "title": "합성 문제", "subject": "과학", "body": "합성 질문",
            "question_type": "essay", "question_config": {}, "evaluation_mode": "score",
        }, "rubrics": [{"label": "근거", "max_score": 2, "description": "관찰 근거",
                        "level_guide": {"0": "없음", "2": "제시함"}, "student_description": "근거를 들었나요?"}]}],
        "assignments": [{"source_id": "local-assignment-1", "problem_source_id": "local-problem-1",
                         "student_source_id": "local-student-1", "starts_at": None, "due_at": None,
                         "allow_late": False}],
        "excluded": {"student_answers_versions_grades_feedback": True},
        "import_policy": {"assignments": "new_private_drafts"},
    }


class MigrationBundleTests(unittest.TestCase):
    def setUp(self):
        self.service = MigrationPreviewHarness()
        self.actor = {"id": "teacher-1", "role": "teacher"}

    def test_preview_requires_online_student_mapping_and_reports_safe_scope(self):
        result = self.service.preview_migration(self.actor, {
            "package": package(), "target_class_id": "online-class",
            "student_map": {"local-student-1": "online-student-1"},
        })
        self.assertEqual(result["student_count"], 1)
        self.assertEqual(result["problem_count"], 1)
        self.assertEqual(result["assignment_count"], 1)
        self.assertTrue(any("비공개 이관 보관함" in message for message in result["warnings"]))
        self.assertTrue(self.service.asserted)
        self.assertEqual(self.service.db.collection("migrationImports").rows, {})
        self.assertEqual(self.service.created_problems, {})
        self.assertEqual(self.service.assessment.created, {})

    def test_confirmed_import_creates_drafts_and_retry_does_not_duplicate(self):
        payload = {"package": package(), "target_class_id": "online-class",
                   "student_map": {"local-student-1": "online-student-1"}}
        preview = self.service.preview_migration(self.actor, payload)
        request = {**payload, "preview_hash": preview["preview_hash"], "reviewed": True}
        result = self.service.import_migration(self.actor, request)
        repeated = self.service.import_migration(self.actor, request)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["problem_count"], 1)
        self.assertEqual(result["assignment_count"], 1)
        self.assertEqual(result["record_count"], 0)
        self.assertEqual(result, repeated)
        self.assertEqual(len(self.service.created_problems), 1)
        self.assertEqual(len(self.service.assessment.created), 1)
        self.assertNotIn("student_map", result)
        receipt = self.service.db.collection("migrationImports").rows[result["job_id"]]
        self.assertEqual(receipt["problem_map"], {})
        self.assertEqual(receipt["assignment_map"], {})
        self.assertNotIn("student_map", result)
        receipt = self.service.db.collection("migrationImports").rows[result["job_id"]]
        self.assertEqual(receipt["problem_map"], {})
        self.assertEqual(receipt["assignment_map"], {})

    def test_preview_rejects_ambiguous_student_mapping(self):
        data = package()
        data["students"].append({"source_id": "local-student-2", "name": "합성 학생 2", "number": "2"})
        with self.assertRaises(Exception):
            self.service.preview_migration(self.actor, {
                "package": data, "target_class_id": "online-class",
                "student_map": {"local-student-1": "online-student-1", "local-student-2": "online-student-1"},
            })

    def test_preview_rejects_assignment_reference_outside_package(self):
        data = package()
        data["assignments"][0]["problem_source_id"] = "missing-problem"
        with self.assertRaises(Exception):
            self.service.preview_migration(self.actor, {
                "package": data, "target_class_id": "online-class",
                "student_map": {"local-student-1": "online-student-1"},
            })

    def test_v2_import_archives_allowlisted_records_with_target_links_and_review_state(self):
        data = package()
        data["format"] = "think-grow-local-migration/v2"
        data["game_packages"] = []
        data["records"] = {
            "answers": [{"source_id": "local-answer-1", "assignment_id": "local-assignment-1",
                         "student_id": "local-student-1", "body": "합성 답안"}],
            "assignment_resubmission_policies": [{"source_id": "local-assignment-1",
                                                   "assignment_id": "local-assignment-1",
                                                   "allow_resubmission": True, "scope": "assignment"}],
            "essay_exceptions": [{"source_id": "local-exception-1", "assignment_id": "local-assignment-1",
                                  "student_id": "local-student-1", "allow_resubmission": True}],
            "curriculum_releases": [{"source_id": "local-release-1", "owner_id": "local-teacher",
                                     "reviewed_at": "2026-01-01T00:00:00Z"}],
            "audit_logs": [{"source_id": "local-audit-1", "target_id": "local-answer-1",
                            "action": "grade", "details": {"score": 2}}],
            "retention_policies": [{"source_id": "local-policy-1", "class_id": "local-class",
                                    "status": "approved", "retention_days": 365}],
            "votes": [{"source_id": "local-poll-1", "class_id": "local-class",
                       "status": "closed", "options": [{"text": "가", "votes": 1}]}],
        }
        data["record_count"] = sum(map(len, data["records"].values()))
        request = {"package": data, "target_class_id": "online-class",
                   "student_map": {"local-student-1": "online-student-1"}}
        preview = self.service.preview_migration(self.actor, request)
        self.assertEqual(preview["record_count"], 7)
        self.assertEqual(preview["record_category_counts"]["answers"], 1)
        request.update(preview_hash=preview["preview_hash"], reviewed=True)
        result = self.service.import_migration(self.actor, request)
        self.assertEqual(result["record_count"], 7)
        rows = self.service.db.collection("migrationRecords").rows
        answer = next(row for row in rows.values() if row["category"] == "answers")
        self.assertEqual(answer["target_refs"]["class_id"], "online-class")
        self.assertEqual(answer["target_refs"]["student_id"], "online-student-1")
        self.assertEqual(answer["target_refs"]["assignment_id"], "online-assignment-1")
        resubmission = next(row for row in rows.values() if row["category"] == "assignment_resubmission_policies")
        self.assertEqual(resubmission["record"]["allow_resubmission"], True)
        self.assertEqual(resubmission["review_state"], "archived_not_activated")
        curriculum = next(row for row in rows.values() if row["category"] == "curriculum_releases")
        self.assertEqual(curriculum["review_state"], "requires_relink_and_review")
        policy = next(row for row in rows.values() if row["category"] == "retention_policies")
        self.assertEqual(policy["review_state"], "pending_online_confirmation")
        audit = next(row for row in rows.values() if row["category"] == "audit_logs")
        self.assertEqual(audit["review_state"], "historical_unverified")
        self.assertEqual(self.service.import_migration(self.actor, request), result)
        self.assertEqual(len(self.service.db.collection("migrationRecords").rows), 7)

    def test_v2_rejects_unlisted_categories_and_credentials(self):
        data = package()
        data.update(format="think-grow-local-migration/v2", records={}, record_count=0, game_packages=[])
        data["records"] = {"essay_sessions": [{"source_id": "session-1"}]}
        request = {"package": data, "target_class_id": "online-class",
                   "student_map": {"local-student-1": "online-student-1"}}
        with self.assertRaises(Exception):
            self.service.preview_migration(self.actor, request)

    def test_v2_game_package_is_inspected_quarantined_and_idempotent(self):
        data = package()
        data.update(format="think-grow-local-migration/v2", records={}, record_count=0,
                    game_packages=[game_package()])
        fake_game = DummyGameService()
        self.service.game_service_provider = lambda: fake_game
        request = {"package": data, "target_class_id": "online-class",
                   "student_map": {"local-student-1": "online-student-1"}}
        preview = self.service.preview_migration(self.actor, request)
        self.assertEqual(preview["game_package_count"], 1)
        self.assertEqual(preview["game_titles"], ["합성 게임"])
        request.update(preview_hash=preview["preview_hash"], reviewed=True)
        result = self.service.import_migration(self.actor, request)
        self.assertEqual(result["game_package_count"], 1)
        self.assertEqual(result, self.service.import_migration(self.actor, request))
        self.assertEqual(len(fake_game.created), 1)
        data["records"] = {"answers": [{"source_id": "answer-1", "api_key": "not-allowed"}]}
        data["record_count"] = 1
        with self.assertRaises(Exception):
            self.service.preview_migration(self.actor, request)


if __name__ == "__main__":
    unittest.main()
